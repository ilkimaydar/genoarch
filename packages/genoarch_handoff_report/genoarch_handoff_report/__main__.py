"""`python -m genoarch_handoff_report <example input> [golden output]` runs the worked example."""

import sys

from .example import main

raise SystemExit(main(sys.argv[1:]))
