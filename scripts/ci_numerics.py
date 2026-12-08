"""Full reproducible campaign used by CI."""
from archimedefan.pipeline import run_campaign
run_campaign("artifacts/campaign", samples=128, seed=50401)
