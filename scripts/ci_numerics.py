"""Full reproducible campaign used by CI."""
from archimedefan.pipeline import run_campaign
from archimedefan.packaging import create_bundle
from archimedefan.io import write_json
run_campaign("artifacts/campaign", samples=128, seed=50401)
write_json("artifacts/bundle-receipt.json", create_bundle("artifacts/campaign", "artifacts/archimedefan-research.zip"))
