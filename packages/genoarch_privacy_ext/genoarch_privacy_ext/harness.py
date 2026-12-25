"""Synthetic corpus generator and recall harness beyond `genoarch_privacy.synthetic` (SF3 task F3-13; acceptance tests AT-1, AT-2, AT-3 and section 7).

What `genoarch_privacy` already has: a seeded note generator, a recall report per identifier kind, and one-sided Clopper-Pearson bounds. Gaps this module fills:

* AT-1 asks for at least 299 synthetic spans of each pattern class, and the existing generator merges SSN-like with MRN-like and URL with IP, and has about
  143 SSN-like spans in 1,000 notes. `pattern_class_cases` writes 299 of each of seven classes, one class per case.
* AT-2 asks for a lower bound per language and per OCR-noise variant, and that an unsupported language abstains. `ocr_noise` is a length-preserving
  character-confusion variant (so the true offsets stay valid); `language_abstention` checks the abstention for other language tags and for look-alike scripts.
  The noise rate, the language tags and the look-alike map are picks (UNVERIFIED: SF3 names the variants without values).
* AT-3 asks for no redaction of syndrome or gene names in 200 notes and for eponym-equal surnames to be redacted after a name context. `eponym_cases` draws
  its phrases from the label table under test, because phrases from another vocabulary measure nothing (with the small synthetic table the existing
  generator's eponyms are altered in about two thirds of its notes, since that table does not hold them).
* Section 7: long text is chunked. `chunk_boundary_check` places an identifier across the cut.

Everything here is written by this package's own generator, in sentences it built, with vocabulary the detectors know. Recall figures say how well
the code finds
what its generator wrote, nothing about real case notes, other languages, scans or deliberate obfuscation; the specification's floors are targets, not
measured properties of real data.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Iterable, Optional

from genoarch_privacy import PrivacyRequest, assess
from genoarch_privacy.assess import AssessContext
from genoarch_privacy.constants import CHUNK_CHARS
from genoarch_privacy.detect import detect_text, language_problem
from genoarch_privacy.labels import LabelTable
from genoarch_privacy.redact import RedactionOptions, redact
from genoarch_privacy.synthetic import SyntheticNote, clopper_pearson_lower

AT = chr(64)
SEED = 20261225
PER_CLASS = 299  # SF3 AT-1: zero misses in 299 spans give a one-sided 95% lower bound of 0.990
NAME_FLOOR_N = 59  # SF3 section 5: zero misses in 59 spans give 0.950
FLOOR_PATTERN = 0.99  # SF3 AT-1, a target
FLOOR_NAMES = 0.95  # SF3 AT-2, a target
OCR_NOISE_RATE = 0.05  # UNVERIFIED pick
LANGUAGE_TAGS = ("de", "fr", "es")  # UNVERIFIED picks: SF3 AT-2 says "per language" and names none
LOOK_ALIKE = {"a": "\u0430", "e": "\u0435", "o": "\u043e", "p": "\u0440", "c": "\u0441", "x": "\u0445", "y": "\u0443"}  # Latin letters to Cyrillic look-alikes
OCR_CONFUSIONS = {"O": "0", "0": "O", "l": "1", "1": "l", "I": "l", "S": "5", "5": "S", "B": "8", "8": "B"}  # length-preserving
PATTERN_CLASSES = ("email", "phone", "ssn_like", "mrn_like", "url", "ip", "date")
EPONYM_PHRASES = ("Marfan syndrome", "Cornelia de Lange syndrome", "Horner syndrome", "Fakeus syndrome", "Mockfield disease", "Stubbs syndrome")
SURNAME_CONTEXTS = ("Dr", "Mr", "Mrs", "patient")
GENE_SYMBOLS = ("KMT2D", "SCN1A", "MOCKG1", "SYNTHGENE1", "SYNTHGENE2")  # the symbols of the SYNTHETIC label table
FILLER_WORDS = ("the", "child", "was", "seen", "with", "global", "delay", "and", "seizures", "since", "infancy")


@dataclass(frozen=True)
class Case:
    """One synthetic text, with the span that must be removed (or, for a keep case, the span that must stay)."""

    cls: str
    text: str
    start: int
    end: int


def _case(cls: str, before: str, value: str, after: str) -> Case:
    return Case(cls, before + value + after, len(before), len(before) + len(value))


def pattern_class_cases(per_class: int = PER_CLASS, seed: int = SEED) -> list[Case]:
    """`per_class` cases of each of the seven AT-1 classes, in a fixed order. Every value is invented (reserved example names and fictional number ranges)."""
    rng = random.Random(seed)
    out: list[Case] = []
    for i in range(per_class):
        n, h = rng.randint(1000, 999999), rng.randint(1, 250)
        local = rng.choice(("pat.testcase", "case.contact", "family.sample", "mock.parent")) + str(rng.randint(1, 999))
        phone = rng.choice((f"555-01{i % 100:02d}", f"(555) 010-01{i % 100:02d}", f"555-010-01{i % 100:02d}", f"555.010.01{i % 100:02d}"))
        year, month, day = rng.randint(2008, 2026), rng.randint(1, 12), rng.randint(13, 28)
        date = rng.choice((f"{year}-{month:02d}-{day:02d}", f"{day:02d}/{month:02d}/{year}", f"{month}/{day}/{year}"))
        out += [
            _case("email", "Contact ", f"{local}{AT}example.org", ". The child has seizures."),
            _case("phone", "Mother ", phone, ". The child has seizures."),
            _case("ssn_like", "The record lists ", f"SSN 000-00-{n % 10000:04d}", ". The child has seizures."),
            _case(
                "mrn_like",
                "Seen under ",
                rng.choice((f"MRN SYN-{n}", f"MRN: {n:07d}", f"patient id: SYN-{n}", f"record no. SYN-{n}")),
                ". The child has seizures.",
            ),
            _case(
                "url",
                "See ",
                rng.choice((f"https://example.org/case/{n}", f"www.example.com/family/{n}", f"example.net/portal/{n}")),
                ". The child has seizures.",
            ),
            _case("ip", "Logged from ", rng.choice((f"192.0.2.{h}", "2001:db8::" + format(rng.randint(1, 999), "x"))), ". The child has seizures."),
            _case("date", "Seen on ", date, ". The child has seizures."),
        ]
    return out


def _covered(start: int, end: int, intervals: Iterable[tuple[int, int]]) -> bool:
    merged: list[list[int]] = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return any(a <= start and end <= b for a, b in merged)


def removed_flags(items: list[tuple[str, str, list[tuple[int, int]]]], ctx: AssessContext) -> list[list[bool]]:
    """For each `(id, text, [(start, end), ...])`, whether each span is wholly inside a detected span that is not a keep span (replaced or flagged
    for review)."""
    out = []
    for note_id, text, spans in items:
        hits = detect_text(text, ctx.detect)
        _, final = redact([(note_id, text)], {note_id: hits}, RedactionOptions())
        changed = [(s.start, s.end) for s in final if s.action != "keep"]
        out.append([_covered(a, b, changed) for a, b in spans])
    return out


def bound(removed: int, n: int, alpha: float = 0.05) -> dict[str, Any]:
    """`n`, `removed`, the recall (four places) and its exact one-sided lower bound (six places, so a floor is compared without rounding it up)."""
    return {
        "n": n,
        "removed": removed,
        "recall": round(removed / n, 4) if n else None,
        "lower_bound_95": round(clopper_pearson_lower(removed, n, alpha), 6) if n else None,
    }


def pattern_class_recall(ctx: AssessContext, per_class: int = PER_CLASS, seed: int = SEED) -> dict[str, dict[str, Any]]:
    """AT-1: removed counts and lower bounds per pattern class on `pattern_class_cases`."""
    cases = pattern_class_cases(per_class, seed)
    flags = removed_flags([(f"c{i}", c.text, [(c.start, c.end)]) for i, c in enumerate(cases)], ctx)
    table: dict[str, list[bool]] = {name: [] for name in PATTERN_CLASSES}
    for case, flag in zip(cases, flags):
        table[case.cls].append(flag[0])
    return {name: bound(sum(vals), len(vals)) for name, vals in table.items()}


def ocr_noise(text: str, rate: float = OCR_NOISE_RATE, seed: int = SEED, index: int = 0) -> str:
    """The text with look-alike characters swapped at `rate` (O and 0, l and 1 and I, S and 5, B and 8). Length-preserving, deterministic per (seed, index)."""
    rng = random.Random(seed * 10007 + index)
    return "".join(OCR_CONFUSIONS[ch] if ch in OCR_CONFUSIONS and rng.random() < rate else ch for ch in text)


def noisy_notes(notes: list[SyntheticNote], rate: float = OCR_NOISE_RATE, seed: int = SEED) -> list[SyntheticNote]:
    """The notes with OCR noise applied; the true offsets are unchanged because the substitution keeps the length."""
    return [SyntheticNote(n.id + "_ocr", n.stratum, ocr_noise(n.text, rate, seed, i), n.truth, n.distractors) for i, n in enumerate(notes)]


NAME_KINDS = {"names": ("name_dict", "name_heldout"), "places": ("place_dict", "place_heldout", "street"), "orgs": ("org_dict", "org_heldout")}


def name_group_recall(notes: list[SyntheticNote], ctx: AssessContext) -> dict[str, dict[str, Any]]:
    """AT-2: removed counts and lower bounds for names, places and organisations over standard notes (replaced or flagged for review; not necessarily
    the right class)."""
    standard = [n for n in notes if n.stratum == "standard"]
    flags = removed_flags([(n.id, n.text, [(t.start, t.end) for t in n.truth]) for n in standard], ctx)
    counts = {group: [0, 0] for group in NAME_KINDS}
    for note, flag in zip(standard, flags):
        for truth, ok in zip(note.truth, flag):
            for group, kinds in NAME_KINDS.items():
                if truth.kind in kinds:
                    counts[group][0] += int(ok)
                    counts[group][1] += 1
    return {group: bound(removed, n) for group, (removed, n) in counts.items()}


def language_abstention(note_texts: list[str], request_for: Any, ctx: AssessContext) -> dict[str, Any]:
    """AT-2, unsupported language: for each text, a request with another language tag, and one with look-alike scripts, must abstain at an outward
    step and carry no text.

    `request_for(text, lang)` returns a request mapping (the caller owns the governance block). Returns counts of requests and of abstentions with PRIV_BLOCKED.
    """
    total = blocked = 0
    for text in note_texts:
        variants = [(text, tag) for tag in LANGUAGE_TAGS] + [("".join(LOOK_ALIKE.get(c, c) for c in text), "en")]
        for body, lang in variants:
            report = assess(PrivacyRequest.model_validate(request_for(body, lang)), context=ctx)
            total += 1
            blocked += int(report.verdict == "abstain" and report.abstain is not None and report.abstain.code == "PRIV_BLOCKED" and not report.redacted)
    return {"requests": total, "blocked_without_text": blocked}


def eponym_cases(table: LabelTable, n: int = 200, seed: int = SEED) -> list[dict[str, Any]]:
    """`n` notes, each with one eponym phrase and one gene symbol that must stay, and in every second note a name context before an eponym-equal
    surname that must go.

    A phrase is used only when the table holds its head, so a different table gives different notes (or none).
    """
    heads = {" ".join(h) for h in table.heads}
    phrases = [p for p in EPONYM_PHRASES if p.lower().replace(" syndrome", "").replace(" disease", "") in heads]
    genes = [g for g in GENE_SYMBOLS if g in table.genes]
    if not phrases or not genes:
        return []
    rng = random.Random(seed)
    out = []
    for i in range(n):
        phrase, gene = rng.choice(phrases), rng.choice(genes)
        surname = rng.choice(phrases).split()[0]
        parts = ["The child has global developmental delay. ", f"Features overlap {phrase}. ", f"A variant in {gene} was reported. "]
        text = "".join(parts)
        keep = [(text.index(phrase), text.index(phrase) + len(phrase)), (text.index(gene), text.index(gene) + len(gene))]
        go = None
        if i % 2 == 1:
            context = rng.choice(SURNAME_CONTEXTS)
            text += f"{context} {surname} examined the child."
            at = text.rindex(surname)
            go = (at, at + len(surname))
        out.append({"id": f"epo_{i:04d}", "text": text, "keep": keep, "go": go})
    return out


def eponym_guard_check(cases: list[dict[str, Any]], ctx: AssessContext) -> dict[str, Any]:
    """AT-3 counts: kept spans altered (should be 0) and name-context surnames removed (should be all)."""
    altered = kept = went = expected_go = 0
    for case in cases:
        hits = detect_text(case["text"], ctx.detect)
        _, final = redact([(case["id"], case["text"])], {case["id"]: hits}, RedactionOptions())
        changed = [(s.start, s.end) for s in final if s.action != "keep"]
        for a, b in case["keep"]:
            kept += 1
            altered += int(any(s < b and a < e for s, e in changed))
        if case["go"] is not None:
            expected_go += 1
            went += int(_covered(case["go"][0], case["go"][1], changed))
    return {"notes": len(cases), "kept_spans": kept, "kept_spans_altered": altered, "context_surnames": expected_go, "context_surnames_removed": went}


def chunk_boundary_check(ctx: AssessContext, *, size: int = CHUNK_CHARS, offsets: Iterable[int] = range(-40, 6), spaced: bool = True) -> dict[str, Any]:
    """Section 7: an email address whose start lies `offset` characters from the chunk size. Counts the positions tried and those where it was found whole.

    `spaced` text is made of words, so a cut falls at a space before the limit; unspaced text is one run of letters and `|` marks, with no space and
    no line break,
    so the cut falls at the limit itself. `blocked_before_scanning` says whether the language check of `assess` would refuse that text before any scan.
    """
    tried = found = 0
    address = f"pat.testcase{AT}example.org"
    blocked = False
    for offset in offsets:
        position = size + offset
        filler = (" ".join(FILLER_WORDS) + " ") * (position // 40 + 2) if spaced else "abcde|" * (position // 6 + 2)
        text = filler[:position] + address + filler[position + len(address) : position + len(address) + 200]
        start = text.index(address)
        tried += 1
        found += int(any(h.start <= start and start + len(address) <= h.end and h.action != "keep" for h in detect_text(text, ctx.detect)))
        blocked = blocked or language_problem(text, "en") is not None
    return {"size": size, "spaced": spaced, "positions": tried, "found_whole": found, "blocked_before_scanning": blocked}


def at_least_known_floor(group_result: dict[str, Any], floor: float) -> Optional[bool]:
    """True when the lower bound of a group clears `floor`, False when it does not, None when the group has no cases."""
    value = group_result.get("lower_bound_95")
    return None if value is None else value >= floor
