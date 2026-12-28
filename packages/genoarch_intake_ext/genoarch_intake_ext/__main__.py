"""Command line: `python -m genoarch_intake_ext assess FORM.json` prints the assessment of a SYNTHETIC example form; `python -m genoarch_intake_ext udpint`
prints the UDPINT code system. Both print canonical JSON and read nothing but the file named."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

from .assessment import assess_document, assessment_text
from .udpint import publish_text


def main(argv: Optional[list[str]] = None) -> int:
    """Run the command named in `argv` (default: the process arguments); the exit status is 0 on success and 2 for a usage error."""
    args = sys.argv[1:] if argv is None else argv
    if args == ["udpint"]:
        sys.stdout.write(publish_text())
        return 0
    if len(args) == 2 and args[0] == "assess":
        sys.stdout.write(assessment_text(assess_document(json.loads(Path(args[1]).read_text(encoding="utf-8")))))
        return 0
    sys.stderr.write("usage: python -m genoarch_intake_ext assess FORM.json | udpint\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
