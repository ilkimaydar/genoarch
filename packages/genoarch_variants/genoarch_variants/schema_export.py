"""S02 T-01: the JSON Schema of the S02 report, exported from the pydantic model so that a reader outside Python can check a report file.

The schema is a machine-readable copy of `S02Report` (unknown fields are refused, as the model refuses them). It is not the spec's own wording of the
report shape (S02 gives an example and a field list, no schema file), so it is UNVERIFIED as a copy of what the spec means.
The runtime validator stays the pydantic model; this module adds no dependency. Regenerate the committed file with

    python -m genoarch_variants.schema_export > packages/genoarch_variants/schemas/s02_report.schema.json
"""

from __future__ import annotations

import json
from typing import Any, Dict

from .models import S02Report


def s02_report_schema() -> Dict[str, Any]:
    """The JSON Schema (draft 2020-12 as pydantic writes it) of the S02 report."""
    return S02Report.model_json_schema()


def s02_report_schema_text() -> str:
    """The same schema as stable text: sorted keys, two-space indent, one final line break."""
    return json.dumps(s02_report_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    print(s02_report_schema_text(), end="")
