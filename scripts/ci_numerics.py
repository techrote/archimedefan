"""Execute the numerical experiments; no physical validation is implied."""
from pathlib import Path
from archimedefan.io import provenance, write_json, manifest
from archimedefan.annular_gap import AnnularGapConfig, solve_annular_gap, gap_convergence
from archimedefan.aerodynamics import run_aero_campaign
from archimedefan.structure import structural_campaign
from archimedefan.measurements import measurement_demo

output = Path("artifacts/numerics")
output.mkdir(parents=True, exist_ok=True)
write_json(output / "provenance.json", provenance())
write_json(output / "gap.json", solve_annular_gap(AnnularGapConfig()))
write_json(output / "gap_convergence.json", gap_convergence(AnnularGapConfig()))
run_aero_campaign(output / "aerodynamics")
structural_campaign(output / "structure")
measurement_demo(output / "measurements")
write_json(output / "manifest.json", manifest(output))
print("Executed numerical and synthetic-data workflows:", output)
