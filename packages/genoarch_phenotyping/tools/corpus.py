"""Compile and evaluate the synthetic corpus.

    python tools/corpus.py compile [INDEX]     writes tests/data/corpus.synthetic.jsonl from corpus.synthetic.txt
    python tools/corpus.py evaluate [INDEX]    scores the lexical proposer on the compiled corpus and prints the numbers and the errors

INDEX defaults to web/data/index.json.gz of the checkout. The corpus is synthetic: the numbers say nothing about real clinical text.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
ROOT = PACKAGE.parents[1]
for entry in reversed((PACKAGE, ROOT / "core", ROOT / "packages" / "genoarch_schema")):
    sys.path.insert(0, str(entry))

from genoarch_core.index_io import read_index  # noqa: E402
from genoarch_phenotyping import LexicalProposer  # noqa: E402
from genoarch_phenotyping.evaluation import compile_corpus, dump_corpus, evaluate, load_corpus, make_resolver  # noqa: E402

DATA = PACKAGE / "tests" / "data"


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("compile", "evaluate") or len(argv) > 2:
        print(__doc__)
        return 2
    kb = read_index(Path(argv[1]) if len(argv) == 2 else ROOT / "web" / "data" / "index.json.gz")
    if argv[0] == "compile":
        records = compile_corpus(DATA / "corpus.synthetic.txt", make_resolver(kb.term_ids, kb.names))
        (DATA / "corpus.synthetic.jsonl").write_text(dump_corpus(records), encoding="utf-8")
        print(f"compiled {len(records)} texts, {sum(len(r['gold']) for r in records)} gold mentions")
        return 0
    result = evaluate(load_corpus(DATA / "corpus.synthetic.jsonl"), LexicalProposer.from_kb(kb))
    print(json.dumps(result.summary(), indent=1))
    for error in result.errors:
        print(json.dumps(error))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
