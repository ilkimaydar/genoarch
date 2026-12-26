"""Property tests (hypothesis) that tie the models to the exported JSON Schemas."""
from datetime import date

from genoarch_schema.case import CaseSpec
from genoarch_schema.export import SCHEMA_MODELS
from hypothesis import example, given, settings
from hypothesis import strategies as st

from ._contracts import EXAMPLES, model_accepts, put, schema_accepts
from ._strategies import FAST, HPO, JSON_VALUES, TERM_SETS
from ._triage_cases import T01, T02

VARIANT_KEY = st.from_regex(r"(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-[1-9][0-9]{0,9}-[ACGT]{1,5}-[ACGT]{1,5}", fullmatch=True)
INHERITANCE = st.lists(st.sampled_from(["AD", "AR", "XLD", "XLR", "MT", "unknown"]), min_size=1, max_size=3)
KNOWLEDGE_DATE = st.none() | st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31)).map(str)


def leaf_paths(node, prefix=""):
    """Every dotted path to a value in a nested document (dictionary keys with a dot are skipped)."""
    if isinstance(node, dict):
        for key, value in node.items():
            if "." not in key:
                yield from leaf_paths(value, f"{prefix}{key}.")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from leaf_paths(value, f"{prefix}{index}.")
    if prefix:
        yield prefix[:-1]


LEAVES = sorted({(name, path) for name, example in EXAMPLES.items() for path in leaf_paths(example)})
EDIT_CHARS = "ABCXYZ0123456789:-_ .abcxyz"


def value_at(node, path):
    for part in path.split("."):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def edits_of(text: str):
    """Near copies of a string: one character replaced, dropped, doubled or appended, or the case flipped."""
    return st.builds(
        lambda i, c, kind: {
            0: text[:i] + c + text[i + 1:], 1: text[:i] + text[i + 1:], 2: text[:i] + text[i:i + 1] + text[i:], 3: text + c, 4: text.swapcase(),
        }[kind],
        st.integers(min_value=0, max_value=max(len(text) - 1, 0)), st.sampled_from(EDIT_CHARS), st.integers(min_value=0, max_value=4),
    )


def near_values(current):
    """Values close to the current one, so that a fair share of the mutated documents is still valid."""
    if isinstance(current, bool):
        return st.just(not current)
    if isinstance(current, int):
        return st.sampled_from([current - 1, current + 1, 0, 1, -1, 2 * current, 2**64])
    if isinstance(current, float):
        return st.sampled_from([current / 2, current * 2, 0.0, 1.0, -1.0])
    if isinstance(current, str):
        return edits_of(current)
    if isinstance(current, list):
        return st.sampled_from([[], current[:1], current + current[:1], current[::-1]])
    if isinstance(current, dict):
        return st.sampled_from([{}, dict(list(current.items())[:1])])
    return st.sampled_from(["x", 0, [], {}])


@st.composite
def mutations(draw):
    name, path = draw(st.sampled_from(LEAVES))
    return name, path, draw(near_values(value_at(EXAMPLES[name], path)) | JSON_VALUES)


@FAST
@given(
    TERM_SETS, st.sampled_from(["F", "M", "unknown"]), st.sampled_from([None, "GRCh37", "GRCh38"]), INHERITANCE, KNOWLEDGE_DATE, st.none() | HPO,
    st.lists(HPO, max_size=3), st.lists(VARIANT_KEY, unique=True, max_size=5), st.sets(st.sampled_from([0, 1]), max_size=2),
)
def test_a_generated_case_dumps_to_a_document_the_schema_accepts_and_validates_back_to_itself(
    term_sets, sex, assembly, inheritance, asof, onset, modifiers, variant_keys, test_rows
):
    present, absent = term_sets
    tests = [(T01, T02)[i] for i in sorted(test_rows)]
    document = {
        "case_id": "case_synth00001", "created_year": 2026, "knowledge_asof": asof, "requested_stages": ["phenotype_rank"], "sex": sex, "assembly": assembly,
        "phenotype_terms": [{"hpo_id": t, "status": "present"} for t in present] + [{"hpo_id": t, "status": "excluded"} for t in absent],
        "inheritance_models": inheritance, "onset_hpo": onset, "modifier_hpo": modifiers,
        "variants": [{"key": key, "calls": {"P": "het"}} for key in variant_keys],
        "prior_tests_status": "LISTED" if tests else "NONE_DONE",
        "prior_tests": tests,
    }
    case = CaseSpec.model_validate(document)
    dumped = case.model_dump(mode="json", by_alias=True)
    assert schema_accepts("CaseSpec", dumped)
    assert CaseSpec.model_validate(dumped) == case and CaseSpec.model_validate(dumped).spec_hash() == case.spec_hash()


@settings(max_examples=300, deadline=None)
@example(("GovernanceRecord", "platform_uses.sharing_level", False))
@given(mutations())
def test_whatever_a_model_accepts_after_one_value_is_replaced_the_schema_accepts_too(mutation):
    """The schema is never stricter than the model: a model-valid document is schema-valid (the model alone enforces the cross-field rules).

    The explicit example is the boolean false for the sharing level (VER29D-007, NEW15-IMP101-01): the model took it as level 0 while the schema, which
    wants an integer, refused it. Before the explicit example the property found that pair only when the random draw happened to hit it, so the suite
    printed red or green by chance; the example makes the check run on every run.
    """
    name, path, value = mutation
    data = put(EXAMPLES[name], path, value)
    if model_accepts(name, data):
        assert schema_accepts(name, data), (name, path)


@FAST
@given(st.sampled_from(sorted(SCHEMA_MODELS)))
def test_a_valid_example_survives_dump_and_validate_for_every_model(name):
    model = SCHEMA_MODELS[name].model_validate(EXAMPLES[name])
    dumped = model.model_dump(mode="json", by_alias=True)
    assert SCHEMA_MODELS[name].model_validate(dumped) == model and schema_accepts(name, dumped)
