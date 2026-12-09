"""Evidence boundaries shared by command-line and browser outputs."""
MODEL_NOTICE = (
    "Experimental research. Geometry is an unmeasured proxy. Fan curves are "
    "uncalibrated scenarios; gap and structural equations are idealizations. "
    "No physical rotor qualification or allowable speed is provided."
)
SOURCES = [
    {"id":"R1","title":"Rotating-ring leakage under changing load — PIV (2021)",
     "url":"https://doi.org/10.3390/ijtpp6040040","kind":"Primary experiment"},
    {"id":"R2","title":"Tip-leakage noise with a rotating shroud (2016)",
     "url":"https://doi.org/10.1016/j.jsv.2016.04.009","kind":"Primary experiment; abstract/excerpt"},
    {"id":"R3","title":"Rotating instability with a shrouded rotor (2015)",
     "url":"https://doi.org/10.1177/0957650915595898","kind":"Primary experiment; abstract"},
    {"id":"R4","title":"NASA: examining grid convergence",
     "url":"https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html","kind":"Verification method"},
    {"id":"R5","title":"NASA: physical validation",
     "url":"https://www.grc.nasa.gov/www/wind/valid/tutorial/valassess.html","kind":"Validation method"},
    {"id":"R6","title":"University of Texas: circular Couette base flow",
     "url":"https://farside.ph.utexas.edu/teaching/336L/Fluidhtml/node137.html","kind":"Equation derivation"},
    {"id":"R7","title":"NIST: propagation of measurement uncertainty",
     "url":"https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty",
     "kind":"Measurement method"},
    {"id":"R8","title":"ISO 5801:2017, Amendment 1:2025",
     "url":"https://www.iso.org/standard/88365.html","kind":"Official scope/version only; no compliance claim"},
]
SOURCES.extend([
    {"id":"R10","title":"Leakage patterns and noise with rotating shroud (2019)",
     "url":"https://doi.org/10.3390/ijtpp4030017","kind":"Primary experiment"},
    {"id":"R11","title":"Solidity effects at matched flow and pressure (2025)",
     "url":"https://doi.org/10.3390/ijtpp10030027","kind":"Primary experiment; different fan"},
    {"id":"R12","title":"Deformed-ring geometry, RANS/FEM and URANS (2026)",
     "url":"https://doi.org/10.3390/ijtpp11030038","kind":"Primary computational study with experimental comparison; different fan"},
])
CLAIMS = [
    {"claim":"The band removes the ordinary free blade-tip gap.","status":"Geometric consequence",
     "reason":"True for joined, intact blade-to-band CAD. The external ring-to-housing gap is a separate path.",
     "next":"Measure actual joints, ring ends, clearance and roughness.","sources":[]},
    {"claim":"The fan is free of leakage and tip-region unsteadiness.","status":"Unsupported",
     "reason":"Related banded fans show ring-gap recirculation, separation and reingestion. Shrouded rotors can retain rotating instability.",
     "next":"Gap-resolved measurements or validated unsteady simulations of the actual assembly.","sources":["R1","R3"]},
    {"claim":"The band improves pressure and efficiency.","status":"Unresolved for this rotor",
     "reason":"Removed tip leakage competes with bypass, windage, changed area and wall boundary layers.",
     "next":"Matched pressure-flow curves with shaft power and measurement uncertainty.","sources":["R1"]},
    {"claim":"The band necessarily makes the rotor quieter.","status":"Unsupported",
     "reason":"Leakage around rotating rings can itself be an important noise source.",
     "next":"Calibrated acoustic measurements at matched useful flow and pressure.","sources":["R1","R2","R10","R11"]},
    {"claim":"Small splitters improve restricted-flow performance.","status":"Testable hypothesis",
     "reason":"Potential guidance competes with drag, blockage, incidence and separation. Assumed coefficients are not evidence.",
     "next":"Baseline, small and large splitters with identical main blades and documented comparison constraints.","sources":["R11"]},
    {"claim":"A tighter outer gap is always better.","status":"Unsupported",
     "reason":"The ideal laminar model reduces bypass with gap but increases shear cost. Real gaps add unsteady flow and mechanical questions.",
     "next":"Resolve finite ends and measure flow and torque. Evaluate clearance mechanically in a separate programme.","sources":["R1","R6"]},
    {"claim":"Bulk leakage alone determines ring-fan noise.","status":"Unsupported simplification",
     "reason":"Related experiments and validated computations distinguish leakage topology, swirl, periodicity and deformed gap geometry; equal bulk quantities do not determine the same sound field.",
     "next":"Measure actual ring-end geometry, flow structure and spectra at defined duty.","sources":["R10","R11","R12"]},
    {"claim":"Motor airflow and an attachment air gap prove thermal protection.","status":"Not assessed",
     "reason":"No motor geometry, heat-loss map, temperature measurements or thermal-contact model is supplied.",
     "next":"Characterize losses, motor and attachment temperatures and the coupled flow path after separate physical qualification.","sources":[]},
    {"claim":"Convergence verifies the physical prototype.","status":"False equivalence",
     "reason":"Agreement with closed solutions verifies equations and implementation. Prototype validation needs independent physical data.",
     "next":"Keep measured, synthetic, calculated and scenario results distinct.","sources":["R4","R5"]},
    {"claim":"An isotropic ring calculation gives a safe rotor speed.","status":"Outside model scope",
     "reason":"There are no blade roots, print anisotropy, defects, fatigue, creep, hub retention or containment in the annulus model.",
     "next":"Separate controlled engineering qualification. No allowable speed is supplied.","sources":[]},
]


def evidence():
    return {"notice":MODEL_NOTICE,"sources":SOURCES,"claims":CLAIMS,
            "prototype_measurements_available":False,"prototype_cad_available":False,
            "numerical_speed_is_operating_recommendation":False}
