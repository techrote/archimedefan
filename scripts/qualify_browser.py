"""Execute real browser workflows, downloads, plots and responsive layout."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import threading
import traceback
import xml.etree.ElementTree as ET
from playwright.sync_api import sync_playwright
from archimedefan.io import provenance, write_json, sha256_file, source_root
from archimedefan.webserver import LaboratoryServer



def check_blade_pilot(page, path, steps, base_url):
    """Exercise the fixed record through the real UI, API and JSON download."""
    page.locator("#tab-solver_evidence").click()
    page.wait_for_function("()=>document.querySelector('#solver_evidence-status').textContent.includes('Archived evidence loaded')", timeout=90000)
    card = page.locator("#blade-pilot-evidence")
    assert card.is_visible()
    assert page.locator("#blade-pilot-table tbody tr").count() == 2
    assert page.locator("#solver-case option").count() == 8
    assert "Spatial accuracy: unqualified" in card.inner_text()
    assert "Physical fan and rotor qualification: not established" in card.inner_text()
    assert "No efficiency is reported" in card.inner_text()
    assert "Native wall / force replay audit" in card.inner_text()
    response = page.request.post(base_url+"/api/solver_evidence", data={})
    assert response.ok
    api = response.json()["blade_pilot"]
    assert api["fixed_inputs"] and not api["editable_geometry_applied"]
    assert len(api["cases"]) == 2
    for row in api["cases"]:
        assert row["conditions"]["rpm_magnitude"] == 10
        assert row["conditions"]["full_housing_delivered_flow_m3_s"] == .0006
        assert row["qualification"]["native_audit_pass"]
        assert not row["qualification"]["spatial_solution_qualified"]
        assert not row["qualification"]["physical_fan_validated"]
        assert not row["qualification"]["physical_rotor_qualified"]
        assert not row["qualification"]["efficiency_reported"]
        assert f'{row["observables"]["terminal_static_to_static_pressure_rise_pa"]*1000:.6f}' in card.inner_text()
        assert f'{row["observables"]["signed_shaft_input_power_w"]*1e6:.6f}' in card.inner_text()
    with page.expect_download() as event:
        card.get_by_role("button", name="Download blade-pilot evidence JSON", exact=True).click()
    downloaded = path/"blade-pilot-evidence.json"
    event.value.save_as(downloaded)
    exported = json.loads(downloaded.read_text())
    assert exported["cases"] == api["cases"]
    assert exported["source_files"] == api["source_files"]
    assert exported["provenance"]["source_sha256"]
    index = exported["source_files"]["index"]
    assert sha256_file(source_root()/index["path"]) == index["sha256"]
    before = page.locator("#blade-pilot-table").inner_text()
    page.locator("#tab-geometry").click()
    diameter = page.locator("#input-geometry-outer_diameter_mm")
    previous = diameter.input_value()
    diameter.fill(str(float(previous)+2))
    page.get_by_role("button", name="Update geometry", exact=True).click()
    page.wait_for_function("()=>document.querySelector('#geometry-status').textContent.includes('Calculation complete')", timeout=90000)
    page.locator("#tab-solver_evidence").click()
    with page.expect_response(lambda r: r.url.endswith("/api/solver_evidence") and r.request.method == "POST") as event:
        page.get_by_role("button", name="Load archived solver results", exact=True).click()
    changed = event.value.json()["blade_pilot"]
    page.wait_for_function("()=>document.querySelector('#solver_evidence-status').textContent.includes('Archived evidence loaded')", timeout=90000)
    assert changed == api, "Geometry edits changed the fixed archived blade evidence"
    assert page.locator("#blade-pilot-table").inner_text() == before
    card.screenshot(path=str(path/"blade-pilot-desktop.png"))
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(100)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2"), "Blade card overflows mobile viewport"
    page.screenshot(path=str(path/"blade-pilot-mobile.png"), full_page=True)
    page.set_viewport_size({"width": 1600, "height": 1000})
    page.locator("#tab-geometry").click()
    diameter.fill(previous)
    page.get_by_role("button", name="Update geometry", exact=True).click()
    page.wait_for_function("()=>document.querySelector('#geometry-status').textContent.includes('Calculation complete')", timeout=90000)
    steps.append("Fixed blade-pilot card: signed values from hashed records, native/spatial/physical distinction, exact JSON metadata, geometry independence and mobile layout")

def qualify(name, browser_type, base_url, output, headful=False, focus=None):
    path = output / name
    path.mkdir(parents=True, exist_ok=True)
    errors, steps = [], []
    options = {"headless": not headful}
    if name == "chromium":
        options["args"] = ["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    else:
        options["firefox_user_prefs"] = {"webgl.force-enabled": True, "webgl.disabled": False}
    browser = browser_type.launch(**options)
    page = browser.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
    page.on("pageerror", lambda error: errors.append(str(error)))
    def ready(kind):
        page.wait_for_function(
            "(kind)=>{const e=document.querySelector('#'+kind+'-status');return e&&(e.textContent.includes('Calculation complete')||e.classList.contains('bad'));}",
            arg=kind, timeout=90000)
        status = page.locator("#"+kind+"-status").inner_text()
        assert "Calculation complete" in status, kind+": "+status
    result = {"browser": name, "status": "running", "steps": steps, "page_errors": errors,
              "provenance": provenance(), "physical_qualification": False}
    try:
        page.goto(base_url, wait_until="networkidle")
        ready("geometry")
        if focus == "blade-pilot":
            check_blade_pilot(page, path, steps, base_url)
            assert not errors, "Browser errors: "+repr(errors)
            result["status"] = "passed"
            return result
        version = page.locator("#geometry-view").evaluate("(c)=>{const g=c.getContext('webgl');return g?g.getParameter(g.VERSION):null;}")
        assert version, "WebGL mesh rendering is unavailable"
        result["webgl_version"] = version
        before = page.locator("#geometry-view").evaluate("(c)=>c.toDataURL()")
        page.get_by_role("button", name="Side", exact=True).click()
        page.wait_for_timeout(150)
        after = page.locator("#geometry-view").evaluate("(c)=>c.toDataURL()")
        assert before != after, "Camera control did not change the rendered image"
        page.get_by_role("button", name="Isometric", exact=True).click()
        steps.append("WebGL mesh and camera control")
        page.locator("#input-geometry-outer_diameter_mm").fill("180")
        page.get_by_role("button", name="Update geometry", exact=True).click()
        ready("geometry")
        with page.expect_download() as event:
            page.get_by_role("button", name="Parameters JSON", exact=True).click()
        downloaded = event.value
        downloaded.save_as(path / "edited-geometry.json")
        assert json.loads((path / "edited-geometry.json").read_text())["outer_diameter_mm"] == 180
        steps.append("Edited geometry and exact parameter download")
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(path / "geometry-desktop.png"), full_page=True)

        page.locator("#geometry-preset").select_option("axial_swept")
        ready("geometry")
        page.locator("#input-conventional_geometry-chord_tip_mm").fill("30")
        page.get_by_role("button", name="Update geometry", exact=True).click()
        ready("geometry")
        with page.expect_download() as event:
            page.get_by_role("button", name="Parameters JSON", exact=True).click()
        event.value.save_as(path / "edited-axial-geometry.json")
        axial = json.loads((path / "edited-axial-geometry.json").read_text())
        assert axial["geometry_family"] == "conventional_axial_unmatched"
        assert axial["config"]["chord_tip_mm"] == 30
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(path / "axial-reference.png"), full_page=True)
        page.locator("#tab-aerodynamics").click()
        page.wait_for_selector("#aerodynamics-status.bad", timeout=30000)
        assert "unavailable" in page.locator("#aerodynamics-status").inner_text()
        page.locator("#tab-geometry").click()
        page.locator("#geometry-preset").select_option("banded")
        ready("geometry")
        steps.append("Independent axial edit/export and explicit aerodynamic-model refusal")

        for kind in ("aerodynamics", "gap", "structure", "planning"):
            page.locator("#tab-"+kind).click()
            ready(kind)
            count = page.locator("#panel-"+kind+" svg[role=img]").count()
            assert count == 2, f"{kind}: expected two numerical plots, got {count}"
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=str(path / (kind+".png")), full_page=True)
            with page.expect_download() as event:
                page.locator("#panel-"+kind).get_by_role("button", name="Save SVG", exact=True).first.click()
            svg_path = path / (kind+".svg")
            event.value.save_as(svg_path)
            document = ET.parse(svg_path)
            ns = {"s": "http://www.w3.org/2000/svg"}
            assert document.find("s:title", ns) is not None
            assert document.find("s:desc", ns) is not None
            metadata = document.find("s:metadata", ns)
            assert metadata is not None
            embedded = json.loads(metadata.text)
            assert embedded["series"] and embedded["calculation"]
            assert "provenance" in embedded["calculation"]
            assert len(document.findall("s:text", ns)) >= 3, "Export lacks title, legend or scope"
            steps.append(kind+": live calculation, plotted data, self-contained SVG")

        page.locator("#tab-structure").click()
        page.get_by_role("button", name="Calculate dimensionless coupling", exact=True).click()
        page.wait_for_function("()=>document.querySelector('#tip-coupling-status').textContent.includes('Dimensionless calculation complete')", timeout=30000)
        assert page.locator("#tip-coupling-output svg[role=img]").count() == 2
        with page.expect_download() as event:
            page.get_by_role("button", name="Download coupling JSON", exact=True).click()
        event.value.save_as(path / "tip-coupling.json")
        coupling = json.loads((path / "tip-coupling.json").read_text())
        assert coupling["data_kind"] == "dimensionless_mechanism_counterexample"
        assert min(coupling["normalized_omega"]) < 1 < max(coupling["normalized_omega"])
        page.locator("#tip-coupling-coupling_ratio").fill("0.25")
        assert page.locator("#tip-coupling-output").inner_text().strip() == ""
        page.get_by_role("button", name="Calculate dimensionless coupling", exact=True).click()
        page.wait_for_function("()=>document.querySelector('#tip-coupling-status').textContent.includes('Dimensionless calculation complete')", timeout=30000)
        with page.expect_download() as event:
            page.get_by_role("button", name="Download coupling JSON", exact=True).click()
        event.value.save_as(path / "tip-coupling-low-stiffness.json")
        coupling = json.loads((path / "tip-coupling-low-stiffness.json").read_text())
        assert max(coupling["normalized_omega"]) < 1
        page.screenshot(path=str(path / "dimensionless-coupling.png"), full_page=True)
        steps.append("Separate dimensionless free coupling: stiffness and mass can lower every mode; edited results clear")

        page.locator("#tab-planning").click()
        page.locator("#input-planning-differential_floor_standard_uncertainty").fill("0.006")
        page.get_by_role("button", name="Calculate conditional design", exact=True).click()
        ready("planning")
        assert page.locator("#panel-planning .metric strong").first.inner_text() == "Unreachable"
        assert "marginal design assurance" in page.locator("#panel-planning").inner_text()
        steps.append("Nonaveraging calibration floor makes the selected design target explicitly unreachable")

        page.locator("#tab-aerodynamics").click()
        page.locator("#scenario-samples").fill("8")
        page.get_by_role("button", name="Run paired closure scenarios", exact=True).click()
        page.wait_for_function("()=>document.querySelector('#scenario-status').textContent.includes('Scenario calculation complete')", timeout=90000)
        assert "Selected-scenario quantiles" in page.locator("#scenario-output").inner_text()
        assert page.locator("#scenario-output svg[role=img]").count() == 1
        page.get_by_role("button", name="Match shaft power", exact=True).click()
        page.wait_for_function("()=>document.querySelector('#scenario-status').textContent.includes('Scenario calculation complete')", timeout=90000)
        assert "conditional_match" in page.locator("#scenario-output").inner_text()
        with page.expect_download() as event:
            page.get_by_role("button", name="Download scenario JSON", exact=True).click()
        event.value.save_as(path / "matched-power.json")
        matched = json.loads((path / "matched-power.json").read_text())
        assert matched["speed_is_matched"] is False
        assert max(abs(r["shaft_power_residual_w"]) for r in matched["rows"] if r["matched_point"]) < 1e-6
        steps.append("Interactive paired sensitivity and equal-shaft-power numerical matching")

        page.get_by_role("button", name="Match flow and pressure", exact=True).click()
        page.wait_for_function("()=>document.querySelector('#scenario-status').textContent.includes('Scenario calculation complete')", timeout=90000)
        assert "Equal useful flow and static-to-static pressure" in page.locator("#scenario-output").inner_text()
        with page.expect_download() as event:
            page.get_by_role("button", name="Download scenario JSON", exact=True).click()
        event.value.save_as(path / "matched-duty.json")
        duty = json.loads((path / "matched-duty.json").read_text())
        assert duty["speed_is_matched"] is False and duty["shaft_power_is_matched"] is False
        assert max(abs(r["pressure_residual_pa"]) for r in duty["rows"] if r["matched_point"]) < 1e-7
        assert "Not outlet static minus inlet total" in duty["pressure_definition"]
        page.screenshot(path=str(path / "matched-duty.png"), full_page=True)
        steps.append("Same-flow/model-pressure matching with separate shaft inputs and explicit observable definition")
        page.get_by_role("button", name="Compare current geometry family", exact=True).click()
        ready("aerodynamics")
        assert page.locator("#scenario-output").inner_text().strip() == ""
        steps.append("Recalculating the main model clears earlier duty/sensitivity results")

        page.locator("#tab-solver_evidence").click()
        page.wait_for_function("()=>document.querySelector('#solver_evidence-status').textContent.includes('Archived evidence loaded')", timeout=90000)
        assert page.locator("#solver-case option").count() == 8
        page.locator("#solver-case").select_option("curved_n16")
        assert page.locator("#panel-solver_evidence svg[role=img]").count() == 2
        with page.expect_download() as event:
            page.locator("#panel-solver_evidence").get_by_role("button", name="Save SVG", exact=True).first.click()
        event.value.save_as(path / "archived-cfd.svg")
        doc = ET.parse(path / "archived-cfd.svg")
        embedded = json.loads(doc.find("s:metadata", {"s":"http://www.w3.org/2000/svg"}).text)
        assert embedded["calculation"]["displayed_case"] == "curved_n16"
        assert embedded["calculation"]["status"] == "archived_executed_verification"
        assert len(embedded["calculation"]["cases"]) == 8
        assert "not run a new CFD" in embedded["calculation"]["notice"]
        page.screenshot(path=str(path / "archived-cfd.png"), full_page=True)
        steps.append("Archived actual CFD profiles, fixed-case selection and traceable SVG export")
        check_blade_pilot(page, path, steps, base_url)

        page.locator("#tab-measurements").click()
        page.get_by_role("button", name="Load synthetic example", exact=True).click()
        ready("measurements")
        assert "Synthetic" in page.locator("#panel-measurements .section-heading .badge").inner_text()
        assert page.get_by_role("combobox", name="Candidate group", exact=True).input_value() == "3"
        assert "Calibration evidence" in page.locator("#panel-measurements").inner_text()
        page.get_by_role("combobox", name="Reference group", exact=True).select_option("0")
        page.get_by_role("combobox", name="Candidate group", exact=True).select_option("3")
        page.get_by_role("button", name="Compare groups", exact=True).click()
        ready("measurements")
        assert "matched_within_declared_tolerances" in page.locator("#panel-measurements .dataset-label").inner_text()
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(path / "measurements.png"), full_page=True)
        steps.append("Synthetic provenance, CSV reduction and covariance-aware group comparison")

        page.locator("#measurement-csv").fill("record_id,data_kind\nbad,synthetic\n")
        page.get_by_role("button", name="Reduce current dataset", exact=True).click()
        page.wait_for_selector("#measurements-status.bad", timeout=30000)
        assert "Calculation complete" not in page.locator("#measurements-status").inner_text()
        steps.append("Invalid CSV rejected visibly")
        page.locator("#tab-geometry").click()
        page.locator("#input-geometry-band_thickness_mm").fill("0")
        page.get_by_role("button", name="Update geometry", exact=True).click()
        page.wait_for_selector("#geometry-status.bad", timeout=30000)
        assert "Previous valid mesh retained" in page.locator(".view-top").inner_text()
        steps.append("Invalid geometry rejected without pretending the old mesh is current")
        page.locator("#input-geometry-band_thickness_mm").fill("2")
        page.get_by_role("button", name="Update geometry", exact=True).click()
        ready("geometry")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(100)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2"), "Page overflows mobile viewport"
        page.screenshot(path=str(path / "geometry-mobile.png"), full_page=True)
        steps.append("Responsive mobile layout")
        assert not errors, "Browser errors: "+repr(errors)
        result["status"] = "passed"
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = str(exc)
        result["traceback"] = traceback.format_exc()
        try:
            page.screenshot(path=str(path / "failure.png"), full_page=True)
        except Exception:
            pass
        raise
    finally:
        result["browser_version"] = browser.version
        write_json(path / "browser-qualification.json", result)
        browser.close()
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="artifacts/browser")
    parser.add_argument("--browser", choices=("chromium", "firefox", "both"), default="both")
    parser.add_argument("--headful", action="store_true")
    parser.add_argument("--focus", choices=("blade-pilot",), help="Run only the new fixed blade-evidence interactions")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    server = LaboratoryServer(("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    results, failed = [], []
    try:
        with sync_playwright() as playwright:
            names = ("chromium", "firefox") if args.browser == "both" else (args.browser,)
            for name in names:
                try:
                    results.append(qualify(name, getattr(playwright, name),
                                           "http://127.0.0.1:"+str(server.server_port), output, args.headful, args.focus))
                except Exception as exc:
                    failed.append({"browser": name, "error": str(exc)})
                    print(name+": FAILED: "+str(exc), flush=True)
    finally:
        server.shutdown()
        server.server_close()
    write_json(output / "summary.json", {"passed": results, "failed": failed, "provenance": provenance()})
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
