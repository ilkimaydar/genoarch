"""`python -m genoarch_handoff_target <input.json>` runs the worked example."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
