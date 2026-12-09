"""Portable source launcher; use an installed Python 3.11+ numerical environment."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:
    import numpy
    import scipy
    from archimedefan.cli import main
except ImportError as exc:
    print("Install the pinned environment first: python -m pip install -r requirements-lock.txt")
    print("Missing dependency:", exc)
    raise SystemExit(2)
raise SystemExit(main(["serve", "--open", *sys.argv[1:]]))
