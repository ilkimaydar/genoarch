"""Shared loaders for the tests: the SYNTHETIC example files and the blocks built from them (built once, copied per use)."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import genoarch_translation_ext as T
from genoarch_translation_ext import pipeline as P

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
EXAMPLES = PACKAGE / "examples"
GOLDEN = HERE / "golden"
CLAIMS_PIN = 140


def load(name: str) -> Any:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


@dataclass
class Example:
    case: T.CaseView
    up: T.Upstream
    register: T.DocRegister
    table: T.RegTable
    snapshot: T.TrialSnapshot
    claims: list
    env: T.AuditEnv
    schema: T.ExtractSchema
    extract_text: str
    vcf_text: str
    blocks: dict


@lru_cache(maxsize=1)
def _example() -> Example:
    bundle = load("worked_example_input.synthetic.json")
    case, up = T.CaseView.model_validate(bundle["case"]), T.Upstream.model_validate(bundle["upstream"])
    register = T.DocRegister.model_validate(load("document_register.draft.json"))
    table = T.RegTable.model_validate(load("regulatory_pathways.dated.json"))
    snapshot = T.TrialSnapshot.model_validate(load("ctgov_records.synthetic.json"))
    claims, env = P.load_claims(EXAMPLES / "claims.synthetic.json")
    schema = T.ExtractSchema.model_validate(load("extract_schema.synthetic.json"))
    text = (EXAMPLES / "extract_good.synthetic.csv").read_text(encoding="utf-8")
    vcf = (EXAMPLES / "vcf_user.synthetic.vcf").read_text(encoding="utf-8")
    blocks = P.build_all(
        case, up, register=register, table=table, snapshot=snapshot, claims=claims, env=env, claims_pin=CLAIMS_PIN, extract_text=text, extract_schema=schema
    )
    return Example(case, up, register, table, snapshot, claims, env, schema, text, vcf, blocks)


def example() -> Example:
    """The example objects. The case, upstream and register are shared (do not mutate them; use `model_copy`); `blocks` is a deep copy."""
    base = _example()
    return Example(
        base.case,
        base.up,
        base.register,
        base.table,
        base.snapshot,
        base.claims,
        base.env,
        base.schema,
        base.extract_text,
        base.vcf_text,
        copy.deepcopy(base.blocks),
    )


def build(**kw: Any) -> dict:
    """Rebuild the blocks with some inputs replaced (`case`, `up`, `register`, `table`, `snapshot`, `claims`, `env`, ...)."""
    ex = _example()
    args = dict(
        register=ex.register,
        table=ex.table,
        snapshot=ex.snapshot,
        claims=ex.claims,
        env=ex.env,
        claims_pin=CLAIMS_PIN,
        extract_text=ex.extract_text,
        extract_schema=ex.schema,
    )
    case = kw.pop("case", ex.case)
    up = kw.pop("up", ex.up)
    args.update(kw)
    return P.build_all(case, up, **args)


def dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def fk_grade(text: str) -> float:
    """Flesch-Kincaid grade of one text (own implementation; placeholders in braces count as one short word)."""
    import re

    text = re.sub(r"\{[^}]*\}", "x", text)
    sentences = [s for s in re.split(r"[.!?;:]+(?:\s|$)", text) if re.search(r"[A-Za-z]", s)]
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)

    def syllables(word: str) -> int:
        word = word.lower()
        n = len(re.findall(r"[aeiouy]+", word))
        if word.endswith("e") and not word.endswith(("le", "ee")) and n > 1:
            n -= 1
        return max(n, 1)

    return 0.39 * len(words) / len(sentences) + 11.8 * sum(syllables(w) for w in words) / len(words) - 15.59
