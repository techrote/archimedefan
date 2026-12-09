"""Planar generating sections and an exact inviscid verification airfoil.

These are isolated 2-D sections, not a blade-to-blade cascade or a rotor model.
The CAD generating section is extracted before pitch, sweep and cylinder wrap.
"""
from __future__ import annotations

import math
from pathlib import Path
import re

import numpy as np

from .conventional_geometry import ConventionalConfig, _half_thickness, section


def planar_section(name: str, points_per_side: int = 401):
    if name not in ("naca0012", "cad_root", "cad_mid", "cad_tip"):
        raise ValueError("Unknown declared section")
    if isinstance(points_per_side, bool) or not isinstance(points_per_side,int) or not 50 <= points_per_side <= 1000:
        raise ValueError("points_per_side must be an integer 50..1000")
    u = .5 * (1 - np.cos(np.linspace(0, math.pi, points_per_side)))
    c = ConventionalConfig()
    if name == "naca0012":
        chord = 1.
        y = 5 * .12 * (.2969*np.sqrt(u)-.1260*u-.3516*u*u+.2843*u**3-.1015*u**4)
        metadata = {"kind": "unmodified_planar_NACA_0012_finite_TE", "thickness_ratio_parameter": .12,
                    "trailing_edge_over_chord": float(2*y[-1]), "prototype_equivalence": False}
    else:
        fraction = {"cad_root": 0., "cad_mid": .5, "cad_tip": 1.}[name]
        radius = c.hub_diameter_mm/2 + fraction*(c.outer_diameter_mm-c.hub_diameter_mm)/2
        settings = section(c, radius)
        chord = settings["chord_mm"]
        y = _half_thickness(c, u, chord)/chord
        metadata = {"kind": "planar_generating_section_of_separate_axial_CAD", **settings,
                    "radial_fraction": fraction, "trailing_edge_over_chord": c.trailing_edge_thickness_mm/chord,
                    "chord_over_radius": chord/radius, "cad_parameters": c.to_dict(),
                    "prototype_equivalence": False,
                    "omitted_operations": ["quarter-chord placement", "pitch rotation", "spanwise sweep", "cylinder wrapping"],
                    "scope": "The CAD uses a modified NACA thickness polynomial with an explicit u^4 trailing-edge correction. This planar generating section is not the final cylindrical surface or an aerodynamic equivalent of the helical fan."}
    coordinates = np.column_stack((np.concatenate((u[::-1], u[1:])),
                                   np.concatenate((y[::-1], -y[1:]))))
    metadata.update(name=name, points=len(coordinates),
                    sampled_maximum_thickness_over_chord=float(2*np.max(y)))
    return coordinates, metadata


def joukowski_coordinates(epsilon=.1, points=1601):
    if not math.isfinite(epsilon) or not .01 <= epsilon <= .3:
        raise ValueError("epsilon must be finite and in0.01..0.3")
    if isinstance(points, bool) or not isinstance(points, int) or not 101 <= points <= 10001:
        raise ValueError("points must be an integer101..10001")
    radius = 1 + epsilon
    theta = np.linspace(0, math.tau, points)
    zeta = -epsilon + radius*np.exp(1j*theta)
    mapped = zeta + 1/zeta
    leading = -(1+2*epsilon) - 1/(1+2*epsilon)
    chord = 2-leading
    coordinates = np.column_stack(((mapped.real-leading)/chord, mapped.imag/chord))
    coordinates[[0,-1]] = [1.,0.]
    return coordinates, {"epsilon": epsilon, "generating_circle_radius": radius,
                         "unnormalized_leading_edge": leading, "unnormalized_chord": chord,
                         "mapping": "Z=zeta+1/zeta; zeta=-epsilon+(1+epsilon)*exp(i*theta)",
                         "clockwise_circulation_over_speed": "4*pi*(1+epsilon)*sin(alpha)",
                         "scope": "Exact incompressible inviscid isolated-airfoil verification; no viscous validation."}


def joukowski_lift(alpha_deg, epsilon=.1):
    _, m = joukowski_coordinates(epsilon, 101)
    return 8*math.pi*m["generating_circle_radius"]/m["unnormalized_chord"]*math.sin(math.radians(alpha_deg))


def joukowski_pressure(coordinates, alpha_deg, epsilon=.1):
    """Evaluate independent exact Cp at mapped coordinates; handle the TE limit."""
    coordinates = np.asarray(coordinates, dtype=float)
    if coordinates.ndim != 2 or coordinates.shape[1] != 2 or not np.isfinite(coordinates).all():
        raise ValueError("Finite two-dimensional coordinates are required")
    _, m = joukowski_coordinates(epsilon, 101)
    z = (coordinates[:,0]+1j*coordinates[:,1])*m["unnormalized_chord"] + m["unnormalized_leading_edge"]
    radical = np.sqrt(z*z-4+0j)
    roots = np.column_stack(((z+radical)/2,(z-radical)/2))
    mismatch = np.abs(np.abs(roots+epsilon)-(1+epsilon))
    zeta = roots[np.arange(len(roots)), np.argmin(mismatch,axis=1)]
    alpha = math.radians(alpha_deg)
    a = 1+epsilon
    gamma = 4*math.pi*a*math.sin(alpha)
    denominator = 1-1/zeta**2
    numerator = np.exp(-1j*alpha)-np.exp(1j*alpha)*a*a/(zeta+epsilon)**2+1j*gamma/(2*math.pi*(zeta+epsilon))
    trailing = np.abs(zeta-1) < 1e-8
    velocity = np.empty(len(zeta),dtype=complex)
    velocity[~trailing] = numerator[~trailing]/denominator[~trailing]
    velocity[trailing] = math.cos(alpha)/a
    return {"cp": 1-np.abs(velocity)**2,
            "maximum_generating_circle_mismatch": float(np.min(mismatch,axis=1).max())}


def pressure_force(coordinates, cp, alpha_deg):
    """Trapezoidal pressure-force integration on a CCW unit-chord polygon."""
    xy = np.asarray(coordinates,dtype=float)
    pressure = np.asarray(cp,dtype=float)
    if xy.shape != (len(pressure),2) or not np.isfinite(xy).all() or not np.isfinite(pressure).all():
        raise ValueError("Finite matching coordinate/pressure arrays are required")
    delta = np.roll(xy,-1,axis=0)-xy
    mean = .5*(pressure+np.roll(pressure,-1))
    fx = -float(mean@delta[:,1]); fy = float(mean@delta[:,0])
    alpha = math.radians(alpha_deg)
    return {"cl": -fx*math.sin(alpha)+fy*math.cos(alpha),
            "cd_pressure": fx*math.cos(alpha)+fy*math.sin(alpha),
            "cx": fx, "cy": fy}


def read_polar(path):
    """Read actual XFOIL table rows; preserve duplicates and malformed records."""
    path = Path(path)
    if not path.is_file():
        return {"columns": [], "rows": [], "rejected_lines": [], "status": "missing"}
    lines = path.read_text(errors="replace").splitlines()
    columns = None; rows = []; rejected = []; applied = {}
    for line in lines:
        found = re.search(r"Mach\s*=\s*([+\-\d.]+)\s+Re\s*=\s*([+\-\d.]+)\s*[eE]\s*([+\-\d]+).*Ncrit\s*=\s*(.*)",line)
        if found:
            mantissa = found.group(2); exponent = int(found.group(3))
            decimal_places = len(mantissa.partition(".")[2])
            applied = {"mach":float(found.group(1)),"reynolds":float(mantissa)*10**exponent,
                       "reynolds_header_rounding_half_unit":.5*10**(exponent-decimal_places),
                       "ncrit":[float(x) for x in re.findall(r"[+\-]?(?:\d+(?:\.\d*)?|\.\d+)",found.group(4))]}
        fields = line.split()
        if fields and fields[0] == "alpha" and "CL" in fields and "CD" in fields:
            columns = fields
            continue
        if columns is None or not fields or all(set(s)<=set("-") for s in fields):
            continue
        try:
            values = [float(x.replace("D","E")) for x in fields]
            if len(values) != len(columns) or not all(math.isfinite(x) for x in values):
                raise ValueError("Malformed polar row")
        except ValueError:
            rejected.append(line)
            continue
        rows.append(dict(zip(columns,values)))
    return {"columns": columns or [], "rows": rows, "rejected_lines": rejected,"applied_conditions":applied,
            "status": "parsed" if columns else "header_missing"}


def completed_viscous_iterations(log):
    """Match residuals to points explicitly added by XFOIL, never to failures."""
    result = []; residual = None; alpha = None
    for line in log.splitlines():
        found = re.search(r"\brms:\s*([+\-\d.EeDd]+)",line)
        if found:
            try: residual = float(found.group(1).replace("D","E").replace("d","e"))
            except ValueError: residual = None
        found = re.search(r"\ba\s*=\s*([+\-\d.]+)\s+CL\s*=",line)
        if found: alpha = float(found.group(1))
        if "Point added to stored polar" in line:
            result.append({"alpha": alpha, "final_rms": residual})
            residual = None; alpha = None
    return result


def transition_geometry_check(row, coordinates, tolerance=.002):
    """Check printed transition x/c against its fractional contour-node index.

    This output-schema check allows printed rounding and linear versus spline
    interpolation. It is not a physical transition-accuracy tolerance. Column
    names are used exactly as written; no version-dependent swap is attempted.
    """
    xy = np.asarray(coordinates, dtype=float)
    if xy.ndim != 2 or xy.shape[1] != 2 or len(xy) < 3 or not np.isfinite(xy).all():
        raise ValueError("Finite saved panel coordinates are required")
    if not math.isfinite(tolerance) or not 0 < tolerance <= .01:
        raise ValueError("Output-contract tolerance must be positive and at most0.01chord")
    checks = {}
    for side in ("Top", "Bot"):
        x, index = row.get(side+"_Xtr"), row.get(side+"_Itr")
        valid = (isinstance(x,(int,float)) and isinstance(index,(int,float))
                 and math.isfinite(x) and math.isfinite(index)
                 and 0 <= x <= 1.0001 and 1 <= index <= len(xy))
        expected = float(np.interp(index, np.arange(1,len(xy)+1), xy[:,0])) if valid else None
        mismatch = abs(x-expected) if valid else None
        checks[side] = {"transition_x_over_c":x,"fractional_contour_node_index":index,
                        "interpolated_panel_x_over_c":expected,"absolute_mismatch":mismatch,
                        "status":"pass" if valid and mismatch <= tolerance else "fail"}
    return {"status":"pass" if all(v["status"]=="pass" for v in checks.values()) else "fail",
            "absolute_x_over_c_tolerance":tolerance,"sides":checks,
            "scope":"Output-column consistency only; no physical transition validation or automatic column remapping."}
