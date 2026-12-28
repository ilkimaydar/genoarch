"""Structural validator for pedigrees (S16 section 4.1, tasks S16-01 and S16-03): codes, severities, ids and repair hints.

Errors block segregation: duplicate id, self-parent, parent not listed, father coded female or mother coded male, one person as both parents, ancestry
cycle, absent proband. Warnings: unknown parent sex, single parent, disconnected parts, no affected person, unaffected proband. Info: loops and
consanguineous matings, checked against a declared flag. The code names for these come from the spec's example folder (`S16_examples`, the reference
`validate` and `edge_cases_output.json`); codes marked "package pick" in `CHECK_TABLE` are this package's own (UNVERIFIED against any spec) and are
listed in the README. Structure alone cannot expose a sample swap (S16 section 4.1): that needs genotype metrics (`kinship.py`).
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Optional

from genoarch_interop import MAX_PEDIGREE
from genoarch_schema import identifier_shape

from .model import DATE_SHAPE, ID_PATTERN, TOKEN_PATTERN, Check, Pedigree

# code -> (severity, fixed message, repair hint). "pick" in the comment: the code name is this package's, not the spec's.
CHECK_TABLE: dict[str, tuple[str, str, str]] = {
    "E_DUPLICATE_ID": ("error", "an individual id appears on more than one row", "give every person a unique id"),
    "E_SELF_PARENT": ("error", "a person is listed as their own parent", "clear the parent column of the listed person"),
    "E_MISSING_PARENT": ("error", "a parent id has no row of its own", "add a row for the parent, or write 0 for a parent who is not in the dataset"),
    "E_SAME_FATHER_MOTHER": ("error", "father and mother are the same individual", "correct one of the two parent columns"),
    "E_FATHER_CODED_FEMALE": ("error", "a person listed as a father is coded female", "correct the sex of the parent or the parent column of the child"),
    "E_MOTHER_CODED_MALE": ("error", "a person listed as a mother is coded male", "correct the sex of the parent or the parent column of the child"),
    "E_CYCLE": ("error", "a person is their own ancestor", "correct the parent columns along the loop of ancestry"),
    "E_PROBAND_MISSING": ("error", "the proband id is not in the pedigree", "name a proband who has a row"),
    "E_ID_SHAPE": (  # pick
        "error",
        "an id is not a short pseudonymous token (it looks like a name, a date or an identifier)",
        "rename the person to a pseudonym such as S1",
    ),
    "E_CAP_PEDIGREE": (  # name from interop
        "error",
        "the pedigree has more people than the size cap",
        "choose family members, or raise the cap with the owner's decision (D-S16-8)",
    ),
    "E_MZ_TWIN": (  # pick
        "error",
        "a monozygotic twin link is not possible (unknown person, themselves, other parents or different sex)",
        "correct mz_twin_of or the parents",
    ),
    "E_EXT_VALUE": ("error", "an age band or liability class is not a short token", "use a short band label; no dates or free text"),  # pick
    "E_SEX_REQUIRED_XL": ("error", "X-linked analysis needs the sex of every person", "code the sex of the listed people"),  # pick
    "W_PARENT_SEX_UNKNOWN": ("warn", "the sex of a parent is unknown; their role implies it", "code the sex of the parent"),
    "W_SINGLE_PARENT": ("warn", "only one parent is given; an unrelated untyped founder is assumed for the other", "add the other parent, or leave as is"),
    "W_DISCONNECTED": ("warn", "the pedigree has unconnected groups of individuals", "link the groups through parents, or remove the unrelated people"),
    "W_NO_AFFECTED": ("warn", "no individual is coded affected; segregation is not computable", "code the affected relatives"),
    "W_PROBAND_NOT_AFFECTED": ("warn", "the proband is not coded affected", "check the affected status of the proband"),
    "W_EXT_UNKNOWN_ID": ("warn", "extension data names an id that is not in the pedigree; it was skipped", "check the ids in ext against the family block"),
    # genotype, ploidy and relatedness findings (genotype.py, kinship.py); the first two names come from the spec's example folder, the rest are picks
    "E_MENDELIAN_ERROR": (
        "error",
        "a genotype is incompatible with the typed parent or parents",
        "check for a sample swap or a genotype error; do not edit the pedigree to fit",
    ),
    "W_DE_NOVO_CANDIDATE": (
        "warn",
        "a person carries the allele but every parent is typed a non-carrier; parentage must be confirmed",
        "confirm parentage with relatedness data",
    ),
    "E_PLOIDY_MISMATCH": (  # pick
        "error",
        "a genotype code does not fit the sex and the inheritance model (for example hemizygous at an autosomal site)",
        "check the sex coding and the genotype call",
    ),
    "E_MZ_TWIN_DISCORDANT": (  # pick
        "error",
        "two monozygotic twins carry different genotypes, which the one-node twin model cannot hold",
        "check the twin link and the genotype calls",
    ),
    "W_GENOTYPE_CODE_UNKNOWN": (  # pick
        "warn",
        "a genotype code is not one of ref, het, hom, hemi or nocall; the person is treated as untyped",
        "use the CaseSpec call vocabulary",
    ),
    "W_GENOTYPE_UNKNOWN_PERSON": ("warn", "a genotype is given for an id that is not in the pedigree; it was skipped", "check the ids"),  # pick
    "E_RELATEDNESS_MISMATCH": (  # pick
        "error",
        "the supplied kinship of a pair does not match the relationship the pedigree declares",
        "run the sample-swap check or correct the pedigree",
    ),
    "W_RELATEDNESS_UNKNOWN_SAMPLE": ("warn", "a relatedness row names an id that is not in the pedigree; the row was skipped", "check the sample ids"),  # pick
    "I_IDENTITY_NOT_CHECKED": (  # pick
        "info",
        "no relatedness data was supplied, so identity and parentage were not checked against genotypes",
        "supply the relatedness output of Step 2",
    ),
    "W_ENGINE_LIMIT": (  # pick
        "warn",
        "the pedigree is too wide for the in-process likelihood engine; segregation was not computed",
        "use the worker fallback (S16-08) or a smaller pedigree",
    ),
    "I_PEDIGREE_LOOP": ("info", "the pedigree contains a loop; the exact likelihood still applies but costs more", ""),
    "I_CONSANGUINEOUS_MATING": ("info", "the parents of a person share an ancestor", ""),
    "I_CONSANGUINITY_DECLARED_MISMATCH": (  # pick
        "info",
        "the declared consanguinity flag does not match the pedigree for the proband's parents",
        "check the flag or add the missing ancestors",
    ),
}


UNUSABLE_ID = "(id of unusable shape)"


def echo_safe(ids: Iterable[str]) -> tuple[str, ...]:
    """Ids as a check may print them: one that fails the shape rule (name, date or identifier look) is replaced by a fixed token, never echoed."""
    return tuple(i if ID_PATTERN.match(i) and not DATE_SHAPE.match(i) and identifier_shape(i) is None else UNUSABLE_ID for i in ids)


def make_check(code: str, ids: Iterable[str] = ()) -> Check:
    """Build a `Check` from `CHECK_TABLE` (a code outside the table is a programming error). Ids are made echo-safe, except the row names of E_ID_SHAPE."""
    severity, message, hint = CHECK_TABLE[code]
    shown = tuple(ids) if code == "E_ID_SHAPE" else echo_safe(ids)
    return Check(code, severity, tuple(sorted(set(shown))), message, hint)


def ancestors(by_id: dict, person_id: str) -> set[str]:
    """Every ancestor of a person that can be reached through listed parent ids (terminates on a cycle)."""
    out: set[str] = set()
    stack = [person_id]
    while stack:
        person = by_id.get(stack.pop())
        if person is None:
            continue
        for parent in (person.father, person.mother):
            if parent and parent not in out:
                out.add(parent)
                stack.append(parent)
    return out


def has_loop(pedigree: Pedigree) -> tuple[bool, int]:
    """(loop present, number of unconnected groups). Persons and couples form a bipartite graph, so an ordinary sibship is not a loop."""
    known = {p.id for p in pedigree.persons}
    parent: dict[object, object] = {}

    def find(x: object) -> object:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    loop = False
    edges: set[tuple[object, object]] = set()  # each (person, couple) edge once: a couple with several children is one star, not a loop
    for p in pedigree.persons:
        find(p.id)
        if p.father is None and p.mother is None:
            continue
        couple = ("couple", p.father, p.mother)
        for node in (p.father, p.mother, p.id):
            if node is None or node not in known or (node, couple) in edges:
                continue
            edges.add((node, couple))
            a, b = find(node), find(couple)
            if a == b:
                loop = True
            else:
                parent[a] = b
    groups = {find(p.id) for p in pedigree.persons}
    return loop, len(groups)


def proband_parents_consanguineous(pedigree: Pedigree) -> Optional[bool]:
    """Do the proband's two listed parents share an ancestor (or is one the other's ancestor)? None when the proband or a parent is not listed."""
    by = pedigree.by_id()
    proband = by.get(pedigree.proband or "")
    if proband is None or not proband.father or not proband.mother or proband.father not in by or proband.mother not in by:
        return None
    return bool((ancestors(by, proband.father) | {proband.father}) & (ancestors(by, proband.mother) | {proband.mother}))


def validate(pedigree: Pedigree, *, mode: Optional[str] = None, max_persons: Optional[int] = MAX_PEDIGREE, declared_consanguinity: Optional[bool] = None,
             require_proband: bool = False) -> list[Check]:
    """Every structural finding of a pedigree, deduplicated, in a fixed order. `mode` ("AD", "AR" or "XL") adds the sex requirement of X-linked analysis;
    `max_persons` is the size cap (the recommended default of D-S16-8 is 12; None switches it off); `declared_consanguinity` overrides the flag the family
    block declared (for example S19's flag); `require_proband` makes a missing proband an error (the driver sets it)."""
    out: list[Check] = []

    def add(code: str, ids: Iterable[str] = ()) -> None:
        out.append(make_check(code, ids))

    persons = pedigree.persons
    ids = [p.id for p in persons]
    by = pedigree.by_id()
    if max_persons is not None and len(persons) > max_persons:
        add("E_CAP_PEDIGREE")
    # An id that failed the shape rule looked like a name, a date or an identifier: the check names its row, never the text (nothing is echoed).
    shaped = [f"row {n}" for n, i in enumerate(ids, 1) if not ID_PATTERN.match(i) or DATE_SHAPE.match(i) or identifier_shape(i) is not None]
    if shaped:
        add("E_ID_SHAPE", shaped)
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        add("E_DUPLICATE_ID", dup)
    for p in persons:
        for pid in (p.father, p.mother):
            if pid is None:
                continue
            if pid == p.id:
                add("E_SELF_PARENT", [p.id])
            elif pid not in by:
                add("E_MISSING_PARENT", [p.id, pid])
        if p.father is not None and p.father == p.mother:
            add("E_SAME_FATHER_MOTHER", [p.id])
        father, mother = by.get(p.father or ""), by.get(p.mother or "")
        if father is not None and father.sex == "F":
            add("E_FATHER_CODED_FEMALE", [p.id, father.id])
        if mother is not None and mother.sex == "M":
            add("E_MOTHER_CODED_MALE", [p.id, mother.id])
        for q in (father, mother):
            if q is not None and q.sex == "U":
                add("W_PARENT_SEX_UNKNOWN", [q.id])
        if (p.father is None) != (p.mother is None):
            add("W_SINGLE_PARENT", [p.id])
        if not TOKEN_PATTERN.match(p.liability_class) or DATE_SHAPE.match(p.liability_class):
            add("E_EXT_VALUE", [p.id])
        if p.mz_twin_of is not None:
            twin = by.get(p.mz_twin_of)
            sexes_differ = twin is not None and twin.sex != "U" and p.sex != "U" and twin.sex != p.sex
            if twin is None or twin.id == p.id or (twin.father, twin.mother) != (p.father, p.mother) or sexes_differ:
                add("E_MZ_TWIN", [p.id])
    for p in persons:
        if p.id in ancestors(by, p.id):
            add("E_CYCLE", [p.id])
    loop, groups = has_loop(pedigree)
    if loop:
        add("I_PEDIGREE_LOOP")
    for p in persons:
        if p.father and p.mother and p.father in by and p.mother in by:
            shared = (ancestors(by, p.father) | {p.father}) & (ancestors(by, p.mother) | {p.mother})
            if shared:
                add("I_CONSANGUINEOUS_MATING", [p.id, p.father, p.mother])
    if groups > 1:
        add("W_DISCONNECTED")
    if not any(p.status == "A" for p in persons):
        add("W_NO_AFFECTED")
    if pedigree.proband is None and require_proband:
        add("E_PROBAND_MISSING")
    if pedigree.proband is not None:
        if pedigree.proband not in by:
            add("E_PROBAND_MISSING", [pedigree.proband])
        elif by[pedigree.proband].status != "A":
            add("W_PROBAND_NOT_AFFECTED", [pedigree.proband])
    declared = declared_consanguinity if declared_consanguinity is not None else pedigree.declared_consanguinity
    detected = proband_parents_consanguineous(pedigree)
    if declared is not None and detected is not None and declared != detected:
        add("I_CONSANGUINITY_DECLARED_MISMATCH", [pedigree.proband])
    if mode == "XL":
        unknown = [p.id for p in persons if p.sex == "U"]
        if unknown:
            add("E_SEX_REQUIRED_XL", unknown)
    seen: set[tuple] = set()
    unique: list[Check] = []
    for check in out:
        key = (check.code, check.ids)
        if key not in seen:
            seen.add(key)
            unique.append(check)
    return unique


def errors_of(checks: list[Check]) -> list[Check]:
    """The error-level findings (they block segregation)."""
    return [c for c in checks if c.severity == "error"]


__all__ = ["CHECK_TABLE", "ancestors", "errors_of", "has_loop", "make_check", "proband_parents_consanguineous", "validate"]
