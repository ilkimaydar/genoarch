"""Human judgement stays beside computed evidence, never inside it: the proofs (SL08 section 1 and 4.2)."""

import ast
import inspect
from pathlib import Path

import pytest
from genoarch_review import (
    Decision,
    DecisionRevision,
    ExportRecord,
    Note,
    NoteBook,
    ReviewEvent,
    ReviewPolicy,
    S15Dossier,
    S15Item,
    ScreenResult,
    SecondRead,
    ShareGrant,
    ShareRegistry,
    VersionStore,
    build_version,
    export_view,
)
from genoarch_review.models import DossierVersion
from pydantic import ValidationError

from ._helpers import ANALYST, HUMAN, OWNER, T0, dossier, gov_record, item, locked

PACKAGE = Path(__file__).resolve().parent.parent / "genoarch_review"
COMPUTED_FIELDS = {
    "value",
    "label",
    "content_sha256",
    "manifest",
    "pins_digest",
    "panel_versions",
    "knowledge_asof",
    "assembled_at",
    "attribution",
    "licence_class",
}
REVIEW_MODELS = (Note, Decision, DecisionRevision, ReviewEvent, ReviewPolicy, ShareGrant, ExportRecord, SecondRead)


def snapshot(store: VersionStore, version_id: str):
    version = store.get(version_id)
    return version.model_dump_json(), [i.model_dump_json(by_alias=True) for i in store.items(version_id)], version.content_sha256


def test_no_review_record_has_a_field_that_computed_evidence_owns():
    for model in REVIEW_MODELS:
        assert not set(model.model_fields) & COMPUTED_FIELDS, (model.__name__, set(model.model_fields) & COMPUTED_FIELDS)


def test_the_evidence_types_have_no_field_for_a_note_a_decision_or_a_sign_off():
    for model in (S15Item, S15Dossier, DossierVersion):
        assert not {name for name in model.model_fields if any(word in name for word in ("note", "decision", "second_read", "review", "endorse", "bound"))}
    base = dossier().model_dump(by_alias=True)
    for extra in ("notes", "decisions", "review_state", "second_read"):
        with pytest.raises(ValidationError):
            S15Dossier.model_validate({**base, extra: []})
    with pytest.raises(ValidationError):
        S15Item.model_validate({**item().model_dump(by_alias=True), "decision": "retain"})


def test_building_or_storing_a_version_takes_no_human_input():
    assert set(inspect.signature(build_version).parameters) == {"dossier", "version_id", "parent_id", "origin"}
    assert set(inspect.signature(VersionStore.add).parameters) == {"self", "dossier", "origin", "parent_id", "version_id"}


def test_the_content_hash_does_not_move_with_a_note_or_a_decision_but_the_bound_hash_does():
    store, version, review = locked()
    before = version.content_sha256
    book = NoteBook(screen=lambda t: ScreenResult(True, t, "OK"))
    key = store.get(version.version_id).manifest[0].item_key
    assert book.add(
        note_id="n1", version=version, item_key=key, motivation="commenting", scope="case", author=ANALYST, role="analyst", at=T0, body="synthetic"
    ).ok
    assert version.content_sha256 == before == dossier().content_sha256()
    assert review.current_bound_hash() != before and review.bound_hash is not None


def test_a_long_run_of_review_actions_leaves_the_evidence_byte_identical():
    store, version, review = locked()
    before = snapshot(store, version.version_id)
    book = NoteBook(screen=lambda t: ScreenResult(True, t, "OK"))
    shares = ShareRegistry()
    record = gov_record()
    items = store.items(version.version_id)
    for n, entry in enumerate(version.manifest):
        assert book.add(
            note_id=f"n{n}",
            version=version,
            item_key=entry.item_key,
            motivation="assessing",
            scope="case",
            author=ANALYST,
            role="analyst",
            at=T0,
            tag={"kind": "contradicts", "evidence_type": "segregation"},
            reason_code="phenotype_mismatch",
        ).ok
    assert shares.grant(
        grant_id="g1",
        record=record,
        version=version,
        grantee="acct_c",
        flags=("see",),
        actor=OWNER,
        role="owner",
        session=HUMAN,
        at="2026-12-11T09:30:00Z",
        expires_at="2027-01-10T09:30:00Z",
    ).ok
    assert shares.view("g1", presenter="acct_c", at="2026-12-12T09:30:00Z", version=version, items=items).ok
    exported = [export_view(i) for i in items]
    assert exported
    assert snapshot(store, version.version_id) == before
    assert dossier().content_sha256() == version.content_sha256


def test_a_value_leaves_exactly_as_it_was_computed_with_no_rounding_or_rewrite():
    entry = item("gate", {"score": 0.384, "threshold": 0.78, "verdict": "ABSTAINED"})
    assert export_view(entry)["value"] == {"score": 0.384, "threshold": 0.78, "verdict": "ABSTAINED"}


def test_stored_evidence_cannot_be_assigned_to():
    store, version, _ = locked()
    first = store.items(version.version_id)[0]
    with pytest.raises(ValidationError):
        first.value = {"n": 2}  # type: ignore[misc]
    with pytest.raises(ValidationError):
        version.manifest = ()  # type: ignore[misc]
    assert isinstance(store.items(version.version_id), tuple)


def test_a_needs_followup_tag_leaves_as_a_human_assertion_that_is_never_calibrated():
    store, version, _ = locked()
    book = NoteBook(screen=None)
    key = version.manifest[0].item_key
    out = book.add(
        note_id="n1",
        version=version,
        item_key=key,
        motivation="tagging",
        scope="case",
        author=ANALYST,
        role="analyst",
        at=T0,
        tag={"kind": "needs_followup", "evidence_type": "segregation"},
    )
    assert out.ok
    (gap,) = book.followups_for_l4(version.case_id)
    assert (gap.asserted_by, gap.calibrated, gap.evidence_type) == ("human", False, "segregation")
    assert set(gap.__dict__) == {"case_id", "item_key", "evidence_type", "note_id", "asserted_by", "calibrated"}  # no body, no number


def local_imports(path: Path) -> set[str]:
    """Names of the sibling modules a file imports with a relative import (`from .x import y` gives x; `from . import x` gives x)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            if node.module:
                found.add(node.module.split(".")[0])
            else:
                found.update(alias.name for alias in node.names)
    return found


def test_the_evidence_side_modules_do_not_import_the_human_side():
    human = {"notes", "review", "shares", "outward", "bundle", "screen", "example"}
    for name in ("models", "hashing", "versions", "licensing", "timeutil"):
        assert not local_imports(PACKAGE / f"{name}.py") & human, name


def test_no_human_side_module_writes_into_a_record_by_a_back_door():
    for name in ("notes", "review", "shares", "outward", "bundle"):
        text = (PACKAGE / f"{name}.py").read_text(encoding="utf-8")
        tree = ast.parse(text)
        calls = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        assert not calls & {"setattr", "delattr", "exec", "eval"}, name
        assert "__setattr__" not in text and "__dict__[" not in text and "object.__setattr__" not in text, name
