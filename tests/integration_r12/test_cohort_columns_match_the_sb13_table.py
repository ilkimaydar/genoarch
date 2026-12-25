"""SX2-04 (IMP94 notes, proposed change 2): the cohort rows of the replay package and the SB13 dictionary keep the same six column names in the same order.

`genoarch_replay.cohort_view` returns cohort rows with a shim of the SB13 columns, and `genoarch_translation_ext.export` holds the `cohort_rows` table of step
S15h. Neither package imports the other, so only a root test can keep them in step. All data is SYNTHETIC; nothing here touches the network. Research use only.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
for _name in ("genoarch_replay", "genoarch_translation_ext", "genoarch_dag", "genoarch_schema", "genoarch_interop", "genoarch_prov"):
    _path = str(PACKAGES / _name)
    if _path not in sys.path:
        sys.path.append(_path)


def test_the_replay_cohort_columns_are_the_sb13_cohort_rows_columns():
    from genoarch_replay.cohort_view import COHORT_COLUMNS
    from genoarch_translation_ext.export import TABLES

    assert tuple(col["name"] for col in TABLES["cohort_rows"][1]) == COHORT_COLUMNS
    assert len(COHORT_COLUMNS) == 6 and len(set(COHORT_COLUMNS)) == 6
