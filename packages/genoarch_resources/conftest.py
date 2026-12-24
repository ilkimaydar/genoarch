"""Put this package directory on sys.path so the tests import genoarch_resources without installing it."""

import sys
from pathlib import Path

PACKAGE_DIR = str(Path(__file__).resolve().parent)
if PACKAGE_DIR not in sys.path:
    sys.path.insert(0, PACKAGE_DIR)
