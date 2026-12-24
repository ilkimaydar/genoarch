"""Puts this package directory on sys.path (and the sibling provenance and schema packages, when present) and registers the Hypothesis profile."""
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
for path in (PACKAGE_DIR, PACKAGE_DIR.parent / "genoarch_prov", PACKAGE_DIR.parent / "genoarch_schema"):
    if path.is_dir() and str(path) not in sys.path:
        sys.path.insert(0, str(path))

try:
    from hypothesis import HealthCheck, settings
except ImportError:  # property tests that need Hypothesis skip themselves; the seeded loops always run
    pass
else:
    settings.register_profile("genoarch", database=None, derandomize=True, deadline=None, max_examples=60, suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile("genoarch")
