import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_literature_bib as BB  # noqa: E402

REC = {"id": "LIB-900", "topic": "EVALUATION", "role": "Method", "year": 2025, "authors": "Doe J, Van Der Berg AB, Study Group, et al.",
       "title": "Synthetic record: 50% of A_B & C", "venue": "Synthetic Journal", "volume": "3", "issue": "2", "pages": "10–15",
       "doi": "10.0000/x", "pmid": "1", "pmcid": "", "pub_type": "Journal Article"}


def test_authors_persons_groups_and_others():
    assert BB.bib_authors(REC["authors"]) == "Doe, J and Van Der Berg, A B and {Study Group} and others"


def test_entry_fields_and_escaping():
    e = BB.entry(REC)
    assert e.startswith("@article{LIB-900,") and "pages = {10--15}" in e and r"50\% of A\_B \& C" in e and "note = {PMID 1}" in e
    conf = BB.entry({**REC, "pub_type": "Conference Paper"})
    assert conf.startswith("@inproceedings{") and "booktitle = {Synthetic Journal}" in conf
    assert BB.entry({**REC, "pub_type": "Preprint"}).startswith("@misc{")


def test_library_file_renders_balanced_unique_entries():
    recs = json.loads((ROOT / "web" / "data" / "literature.json").read_text(encoding="utf-8"))["entries"]
    text = BB.render(recs)
    keys = re.findall(r"^@\w+\{([^,]+),", text, flags=re.M)
    assert len(keys) == len(set(keys)) == len(recs)
    assert text.count("{") == text.count("}")
