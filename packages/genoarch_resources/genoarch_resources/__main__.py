"""Entry point for ``python -m genoarch_resources``."""

import sys

from .cli import run

if __name__ == "__main__":
    sys.exit(run())
