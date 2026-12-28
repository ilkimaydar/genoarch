import sys

from .demo import main

raise SystemExit(main(["genoarch_annotate_ext"] + sys.argv[1:]))
