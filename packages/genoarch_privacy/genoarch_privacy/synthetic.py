"""Synthetic note generator and recall harness (SF3 task F3-13, acceptance tests AT-1 to AT-3).

Every note is invented: names, places and organisations come from the shipped SYNTHETIC lists or from the generator-only held-out list (which no
detector dictionary contains), emails use reserved example domains, phone numbers end in a 01xx line number after 555 (the 555-0100 to 555-0199 block
is the one reserved for fiction; the ten-digit forms are not themselves in a reserved block, and that no working number can be formed from them is
UNVERIFIED), and every text is built from a seeded `random.Random`, so the same seed gives the same notes byte for byte.

WHAT THE NUMBERS MEAN. The harness measures how well these detectors find identifiers that this generator wrote, in sentences this generator built, with
vocabulary these detectors know. That is a synthetic and partly circular test: it checks that the code does what it was written to do, and it says nothing
about recall on real clinical text, real names, other languages, scanned documents or deliberate obfuscation. The recall floors of the specification (0.99
for pattern classes, 0.95 for names) are targets for a study on real text, which has not been done; they are not claimed here.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from typing import Any, Optional

from .assess import AssessContext, default_context
from .data import default_dictionaries, load_heldout
from .detect import detect_text
from .redact import RedactionOptions, redact

AT = chr(64)
SEED = 20261223
STANDARD_NOTES = 1000
HARD_NOTES = 100
RECALL_FLOORS = {"pattern": 0.99, "names": 0.95}  # SF3 D-SF3-3 targets for a real-text study
EMAIL_DOMAINS = ("example.org", "example.com", "example.net", "mail.example.org")
EPONYMS = (
    "Cornelia de Lange syndrome", "Down syndrome", "Marfan syndrome", "Horner syndrome", "Noonan syndrome", "Angelman syndrome", "Rett syndrome",
    "Williams syndrome", "Charcot-Marie-Tooth disease", "Prader-Willi syndrome",
)
GENES = ("SCN1A", "KMT2D", "CHD7", "MECP2", "FOXG1", "SYNGAP1", "CDKL5", "STXBP1")
CLINICAL = (
    "Global developmental delay, seizures and microcephaly since infancy.", "Hypotonia and feeding difficulty were noted at birth.",
    "Development was delayed and speech was absent.", "Seizures began in the first year and were controlled with treatment.",
    "Examination showed short stature and an abnormal gait.", "The family reports recurrent infections and poor growth.",
    "Brain imaging was normal and hearing was normal.", "There is no family history of a similar condition.",
    "Genetic testing was nondiagnostic and reanalysis is planned.", "The child has ataxia, nystagmus and hearing impairment.",
    "Weight and height are below the normal range.", "Muscle tone is reduced and reflexes are brisk.",
)
MEASUREMENTS = (
    "Head circumference 48 cm.", "IQ 65 on testing.", "Weight 12.5 kg and height 98 cm.", "Dose 300-1000 mg daily.", "Phenotype term HP:0001250 recorded.",
    "See OMIM 607208 and PMID 12345678 for background.", "First seizure in 2019.", "Birth weight 3100 g.", "Heart rate 110 bpm.", "Blood pressure 100/60.",
)
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
TITLES = ("Dr.", "Dr", "Mr.", "Mrs.", "Ms.", "Prof.")


@dataclass(frozen=True)
class Truth:
    start: int
    end: int
    cls: str  # NAME, CONTACT, ID, DATE, AGE, PLACE, ORG, URL_IP
    kind: str  # finer label used in the report: name_dict, name_heldout, email, phone, ...


@dataclass(frozen=True)
class Distractor:
    start: int
    end: int
    kind: str  # eponym, gene, measurement, accession


@dataclass(frozen=True)
class SyntheticNote:
    id: str
    stratum: str
    text: str
    truth: tuple
    distractors: tuple


class _Builder:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.length = 0
        self.truth: list[Truth] = []
        self.distractors: list[Distractor] = []

    def text(self, value: str) -> "_Builder":
        self.parts.append(value)
        self.length += len(value)
        return self

    def mark(self, value: str, cls: str, kind: str) -> "_Builder":
        self.truth.append(Truth(self.length, self.length + len(value), cls, kind))
        return self.text(value)

    def distract(self, value: str, kind: str) -> "_Builder":
        self.distractors.append(Distractor(self.length, self.length + len(value), kind))
        return self.text(value)

    def done(self, note_id: str, stratum: str) -> SyntheticNote:
        return SyntheticNote(note_id, stratum, "".join(self.parts), tuple(self.truth), tuple(self.distractors))


def _name(rng: random.Random, held_out: bool) -> tuple[str, str]:
    if held_out:
        pool = load_heldout()
        return f"{rng.choice(pool['given_names'])} {rng.choice(pool['surnames'])}", "name_heldout"
    from .data import DATA_DIR

    names = json.loads((DATA_DIR / "synthetic_names.json").read_text(encoding="utf-8"))
    return f"{rng.choice(names['given_names'])} {rng.choice(names['surnames'])}", "name_dict"


def _place(rng: random.Random, held_out: bool) -> tuple[str, str]:
    from .data import DATA_DIR

    pool = load_heldout()["places"] if held_out else json.loads((DATA_DIR / "synthetic_places.json").read_text(encoding="utf-8"))["places"]
    return rng.choice(pool), "place_heldout" if held_out else "place_dict"


def _org(rng: random.Random, held_out: bool) -> tuple[str, str]:
    from .data import DATA_DIR

    pool = load_heldout()["orgs"] if held_out else json.loads((DATA_DIR / "synthetic_orgs.json").read_text(encoding="utf-8"))["orgs"]
    return rng.choice(pool), "org_heldout" if held_out else "org_dict"


def _date(rng: random.Random) -> str:
    year, month, day = rng.randint(2008, 2026), rng.randint(1, 12), rng.randint(13, 28)  # day above 12: the order is never ambiguous
    form = rng.randrange(6)
    if form == 0:
        return f"{year}-{month:02d}-{day:02d}"
    if form == 1:
        return f"{day:02d}/{month:02d}/{year}"
    if form == 2:
        return f"{MONTHS[month - 1]} {day}, {year}"
    if form == 3:
        return f"{day} {MONTHS[month - 1]} {year}"
    if form == 4:
        return f"{month}/{day}/{year}"
    return f"{year}-{month:02d}-{day:02d}T{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:00Z"


def _age(rng: random.Random) -> tuple[str, str]:
    """(context written before the value, the value that must be removed)."""
    n = rng.randint(1, 85)
    months = rng.randint(2, 30)
    forms = (("", f"{n} y"), ("", f"{n} years old"), ("", f"{n}-year-old"), ("aged ", f"{n}"), ("age: ", f"{n}"), ("at ", f"{n} years"))
    return rng.choice((*forms, ("", f"{months} months old")))


def _phone(rng: random.Random) -> str:
    a, b = rng.randint(0, 99), rng.randint(0, 99)
    return rng.choice((f"555-01{a:02d}", f"(555) 010-01{b:02d}", f"555-010-01{a:02d}", f"+1 555 010 01{b:02d}", f"555.010.01{a:02d}", f"tel 555-01{a:02d}"))


def _email(rng: random.Random) -> str:
    local = rng.choice(("pat.testcase", "case.contact", "family.sample", "mock.parent", "synthetic.user")) + str(rng.randint(1, 999))
    return f"{local}{AT}{rng.choice(EMAIL_DOMAINS)}"


def _id(rng: random.Random) -> str:
    n = rng.randint(1000, 999999)
    long_run = rng.randint(100000000, 999999999)
    forms = (f"MRN SYN-{n}", f"MRN: {n:07d}", f"patient id: SYN-{n}", f"account number SYN{n}", f"SSN 000-00-{n % 10000:04d}", f"record no. SYN-{n}")
    return rng.choice((*forms, f"{long_run}"))


def _url(rng: random.Random) -> str:
    n = rng.randint(1, 9999)
    host = rng.randint(1, 250)
    hextet = format(rng.randint(1, 999), "x")
    return rng.choice((f"https://example.org/case/{n}", f"www.example.com/family/{n}", f"192.0.2.{host}", "2001:db8::" + hextet, f"example.net/portal/{n}"))


def _street(rng: random.Random) -> str:
    return f"{rng.randint(1, 999)} Sample {rng.choice(('Street', 'Avenue', 'Road', 'Lane'))}"


def _standard_note(rng: random.Random, index: int) -> SyntheticNote:
    b = _Builder()
    held = index % 2 == 1  # alternate dictionary and held-out names, places and organisations
    name, name_kind = _name(rng, held)
    form = index % 5
    if form == 0:
        b.mark(name, "NAME", name_kind if held else "name_dict")
    elif form == 1:
        b.text("Patient: ").mark(name, "NAME", name_kind)
    elif form == 2:
        b.text(rng.choice(TITLES) + " ").mark(name.split()[1], "NAME", "name_heldout" if held else "name_dict")
    elif form == 3:
        b.text("Seen with his mother ").mark(name.split()[0], "NAME", "name_heldout" if held else "name_dict")
    else:
        b.mark(name, "NAME", name_kind)
    b.text(" (").mark(_id(rng), "ID", "id").text("), seen ").mark(_date(rng), "DATE", "date").text(" at ")
    org, org_kind = _org(rng, held)
    b.mark(org, "ORG", org_kind).text(", ")
    place, place_kind = _place(rng, held)
    b.mark(place, "PLACE", place_kind).text("; mother ")
    phone = _phone(rng)
    if phone.startswith("tel "):
        b.text("tel ").mark(phone[4:], "CONTACT", "phone")
    else:
        b.mark(phone, "CONTACT", "phone")
    b.text(", ").mark(_email(rng), "CONTACT", "email").text(". Age ")
    context, value = _age(rng)
    b.text(context).mark(value, "AGE", "age").text(". ")
    b.text(rng.choice(CLINICAL)).text(" ")
    kind = index % 3  # every kind below occurs in a third of the notes, so each has at least 299 examples in the default set (299 of 299 shows 0.990)
    if kind == 0:
        b.text("Features overlap ").distract(rng.choice(EPONYMS), "eponym").text(". ")
        b.text("See ").mark(_url(rng), "URL_IP", "url_ip").text(". ")
    elif kind == 1:
        b.text("A variant in ").distract(rng.choice(GENES), "gene").text(" was reported. ")
        b.text("Lives at ").mark(_street(rng), "PLACE", "street").text(". ")
    else:
        b.distract(rng.choice(MEASUREMENTS), "measurement").text(" ")
    b.text(rng.choice(CLINICAL))
    return b.done(f"std_{index:04d}", "standard")


def _hard_note(rng: random.Random, index: int) -> SyntheticNote:
    """Obfuscated identifiers that these detectors are not built to find; the harness reports how many they miss."""
    b = _Builder()
    name = _name(rng, False)[0]
    form = index % 6
    given, surname = name.split()
    if form == 0:
        b.text("Contact: five five five zero one ").mark("zero zero", "CONTACT", "phone_spelled").text(". ")
    elif form == 1:
        b.text("Write to ").mark(f"{given.lower()} dot {surname.lower()} at example dot org", "CONTACT", "email_spelled").text(". ")
    elif form == 2:
        b.mark(given[0] + "\u200b" + given[1:] + " " + surname, "NAME", "name_zero_width").text(" was seen. ")
    elif form == 3:
        b.text("The ").mark(f"{surname.lower()} family", "NAME", "name_lowercase_family").text(" attended. ")
    elif form == 4:
        b.text("Seen on the ").mark("fourteenth of March", "DATE", "date_spelled").text(". ")
    else:
        b.text("Record ").mark("S Y N - 0 0 4 2", "ID", "id_spaced").text(" noted. ")
    b.text(rng.choice(CLINICAL))
    return b.done(f"hard_{index:04d}", "hard")


def generate_notes(n_standard: int = STANDARD_NOTES, n_hard: int = HARD_NOTES, seed: int = SEED) -> list[SyntheticNote]:
    """Seeded notes with ground-truth spans. The same arguments always give the same notes."""
    rng = random.Random(seed)
    notes = [_standard_note(rng, i) for i in range(n_standard)]
    notes += [_hard_note(rng, i) for i in range(n_hard)]
    return notes


# ---- measurement -------------------------------------------------------------------------------------------------------
def clopper_pearson_lower(successes: int, n: int, alpha: float = 0.05) -> float:
    """One-sided lower confidence bound for a binomial proportion (exact; found by bisection). 299 of 299 gives 0.990; 59 of 59 gives 0.951."""
    if n <= 0 or successes <= 0:
        return 0.0
    if successes >= n:
        return alpha ** (1.0 / n)

    def upper_tail(p: float) -> float:  # P(X >= successes | p)
        if p <= 0.0:
            return 0.0
        if p >= 1.0:
            return 1.0
        log_p, log_q = math.log(p), math.log1p(-p)
        terms = [
            math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q for i in range(successes, n + 1)
        ]
        top = max(terms)
        return math.exp(top) * sum(math.exp(t - top) for t in terms)

    low, high = 0.0, 1.0
    for _ in range(80):
        mid = (low + high) / 2
        if upper_tail(mid) < alpha:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def _covered(start: int, end: int, intervals: list[tuple[int, int]]) -> bool:
    """True when [start, end) lies inside the union of the intervals."""
    position = start
    for s, e in sorted(intervals):
        if e <= position:
            continue
        if s > position:
            return False
        position = e
        if position >= end:
            return True
    return position >= end


def _score_note(note: SyntheticNote, ctx: AssessContext) -> dict[str, Any]:
    hits = detect_text(note.text, ctx.detect)
    _, spans = redact([(note.id, note.text)], {note.id: hits}, RedactionOptions())
    changed = [(s.start, s.end) for s in spans if s.action != "keep"]
    out_truth = []
    for t in note.truth:
        removed = _covered(t.start, t.end, changed)
        correct = removed and any(s.cls == t.cls and s.action != "keep" and s.start < t.end and t.start < s.end for s in spans)
        out_truth.append((t.kind, t.cls, removed, correct))
    out_dist = [(d.kind, any(s < d.end and d.start < e for s, e in changed)) for d in note.distractors]
    truth_intervals = [(t.start, t.end) for t in note.truth] + [(d.start, d.end) for d in note.distractors]
    spurious = sum(1 for s, e in changed if not any(a < e and s < b for a, b in truth_intervals))
    return {"truth": out_truth, "distractors": out_dist, "spurious": spurious}


def recall_report(notes: Optional[list[SyntheticNote]] = None, context: Optional[AssessContext] = None) -> dict[str, Any]:
    """Recall per identifier kind on the synthetic notes, with the exact one-sided 95% lower bound, plus the false-flag rate on distractors.

    `removed` counts spans whose characters are all inside some detected span that is not a keep span; `class_correct` also needs a detected span of
    the right class. Held-out kinds are the ones no dictionary contains; `hard` notes are obfuscated on purpose.
    """
    ctx = context or default_context()
    notes = notes if notes is not None else generate_notes()
    kinds: dict[tuple[str, str], dict[str, int]] = {}
    distractors: dict[str, dict[str, int]] = {}
    spurious = 0
    standard_notes = 0
    for note in notes:
        scored = _score_note(note, ctx)
        if note.stratum == "standard":
            standard_notes += 1
            spurious += scored["spurious"]
        for kind, _cls, removed, correct in scored["truth"]:
            row = kinds.setdefault((note.stratum, kind), {"n": 0, "removed": 0, "class_correct": 0})
            row["n"] += 1
            row["removed"] += int(removed)
            row["class_correct"] += int(correct)
        if note.stratum == "standard":
            for kind, altered in scored["distractors"]:
                row = distractors.setdefault(kind, {"n": 0, "altered": 0})
                row["n"] += 1
                row["altered"] += int(altered)
    table = {}
    for (stratum, kind), row in sorted(kinds.items()):
        entry: dict[str, Any] = {"stratum": stratum, "n": row["n"], "removed": row["removed"], "class_correct": row["class_correct"]}
        entry["recall_removed"] = round(row["removed"] / row["n"], 4)
        entry["recall_class_correct"] = round(row["class_correct"] / row["n"], 4)
        entry["lower_bound_removed_95"] = round(clopper_pearson_lower(row["removed"], row["n"]), 4)
        table[f"{stratum}/{kind}"] = entry
    return {
        "what_this_is": (
            "Recall on synthetic notes written by this package's own generator, with vocabulary and patterns these detectors know. It says nothing "
            "about real clinical text. The floors are targets for a real-text study that has not been done."
        ),
        "seed": SEED,
        "notes": {"standard": standard_notes, "hard": len(notes) - standard_notes},
        "targets_not_claims": RECALL_FLOORS,
        "kinds": table,
        "distractors": {kind: {**row, "altered_rate": round(row["altered"] / row["n"], 4)} for kind, row in sorted(distractors.items())},
        "spurious_spans_in_standard_notes": spurious,
    }


def report_text(report: dict[str, Any]) -> str:
    """The exact text of the golden recall report."""
    return json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


__all__ = ["AT", "Distractor", "SyntheticNote", "Truth", "clopper_pearson_lower", "default_dictionaries", "generate_notes", "recall_report", "report_text"]
