"""The run-crate validator: a valid crate passes, every issue code has a negative test that breaks one rule and gets exactly that code, and nothing raises."""
import copy
import hashlib
import json
import random

import pytest
from genoarch_prov import (
    NOTICE,
    SIDECAR_NAME,
    WITHHELD,
    Issue,
    build_run_crate,
    dump_json,
    validate_crate_dir,
    validate_run_crate,
    write_run_crate,
)
from genoarch_prov.crate import CONTEXTS
from prov_helpers import example_chain, example_record, issue_codes_in_source

EMAIL = "person" + "@" + "example.invalid"  # built at run time so that no address is written in this file
TOKEN = "gh" + "p_" + "A" * 30
PIN = "https://example.invalid/udp-synthetic/synthetic_release_db"
ACT = "#act-toy_float_reduce_naive"
OUT = "#output-toy_float_reduce_naive"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    _, chained = example_chain(tmp_path_factory.mktemp("validate") / "p.jsonl")
    return build_run_crate(example_record(), events=chained)


def entity(crate, eid):
    return next(e for e in crate["@graph"] if e["@id"] == eid)


def drop(crate, eid):
    crate["@graph"] = [e for e in crate["@graph"] if e["@id"] != eid]


def set_prop(ent, name, value):
    for item in ent["additionalProperty"]:
        if item["name"] == name:
            item["value"] = value
            return
    ent["additionalProperty"].append({"@type": "PropertyValue", "name": name, "value": value})


def drop_prop(ent, name):
    ent["additionalProperty"] = [p for p in ent["additionalProperty"] if p["name"] != name]


def rehash(crate, sidecar):
    """Make the crate's recorded sidecar hash true again after the sidecar was edited on purpose."""
    digest = hashlib.sha256(dump_json(sidecar).encode("utf-8")).hexdigest()
    entity(crate, SIDECAR_NAME)["identifier"] = [{"@type": "PropertyValue", "name": "sha256", "value": digest}]


def nested(depth):
    value = {}
    for _ in range(depth):
        value = {"a": value}
    return value


CASES = []


def case(code, label, extra=()):
    """Register a mutation that must produce exactly ``code`` (plus ``extra`` codes that it necessarily brings with it)."""
    def register(fn):
        CASES.append(pytest.param(code, fn, {code, *extra}, id=f"{code}-{label}"))
        return fn
    return register


@case("NOT_AN_OBJECT", "list")
def _(crate, sidecar):
    return [], sidecar


@case("NOT_AN_OBJECT", "string")
def _(crate, sidecar):
    return "not a crate", sidecar


@case("NOT_AN_OBJECT", "none")
def _(crate, sidecar):
    return None, sidecar


@case("NESTING_TOO_DEEP", "crate")
def _(crate, sidecar):
    crate["extra"] = nested(70)


@case("NESTING_TOO_DEEP", "sidecar")
def _(crate, sidecar):
    sidecar["extra"] = nested(70)


@case("CONTEXT_UNKNOWN", "other-url")
def _(crate, sidecar):
    crate["@context"] = "https://example.invalid/context"


@case("CONTEXT_UNKNOWN", "missing")
def _(crate, sidecar):
    del crate["@context"]


@case("GRAPH_INVALID", "string")
def _(crate, sidecar):
    crate["@graph"] = "nope"


@case("GRAPH_INVALID", "non-object-member")
def _(crate, sidecar):
    crate["@graph"].append(5)


@case("ENTITY_NO_ID", "missing")
def _(crate, sidecar):
    crate["@graph"].append({"@type": "Thing"})


@case("ENTITY_NO_ID", "empty")
def _(crate, sidecar):
    crate["@graph"].append({"@id": "", "@type": "Thing"})


@case("DUPLICATE_ID", "pin-twice")
def _(crate, sidecar):
    crate["@graph"].append(copy.deepcopy(entity(crate, PIN)))


@case("DESCRIPTOR_MISSING", "removed")
def _(crate, sidecar):
    drop(crate, "ro-crate-metadata.json")


@case("DESCRIPTOR_ABOUT", "about-another-entity")
def _(crate, sidecar):
    entity(crate, "ro-crate-metadata.json")["about"] = {"@id": SIDECAR_NAME}


@case("DESCRIPTOR_CONFORMSTO", "wrong-version")
def _(crate, sidecar):
    entity(crate, "ro-crate-metadata.json")["conformsTo"] = {"@id": "https://w3id.org/ro/crate/1.1"}


@case("ROOT_MISSING", "root-is-not-a-dataset")
def _(crate, sidecar):
    entity(crate, "./")["@type"] = "Thing"


@case("ROOT_PROFILE", "profile-link-removed")
def _(crate, sidecar):
    entity(crate, "./")["conformsTo"] = [{"@id": "#udp-run-profile"}]


@case("ROOT_UDP_PROFILE", "udp-profile-removed")
def _(crate, sidecar):
    entity(crate, "./")["conformsTo"] = entity(crate, "./")["conformsTo"][:1]


@case("ROOT_FIELD_MISSING", "name")
def _(crate, sidecar):
    del entity(crate, "./")["name"]


@case("ROOT_FIELD_MISSING", "date")
def _(crate, sidecar):
    del entity(crate, "./")["datePublished"]


@case("NOTICE_MISSING", "description-without-notice")
def _(crate, sidecar):
    entity(crate, "./")["description"] = "A run."


@case("ROOT_DATE_INVALID", "month-13")
def _(crate, sidecar):
    entity(crate, "./")["datePublished"] = "2026-13-45"


@case("ROOT_DATE_INVALID", "with-time")
def _(crate, sidecar):
    entity(crate, "./")["datePublished"] = "2026-12-23T10:00:00Z"


@case("PROV_RANGE_INVALID", "first-after-last")
def _(crate, sidecar):
    set_prop(entity(crate, "./"), "prov_event_seq_first", 999)


@case("PROV_RANGE_INVALID", "last-missing")
def _(crate, sidecar):
    drop_prop(entity(crate, "./"), "prov_event_seq_last")


@case("PROV_RANGE_INVALID", "boolean-is-not-an-integer")
def _(crate, sidecar):
    set_prop(entity(crate, ACT), "prov_event_seq_first", True)


@case("PROV_RANGE_INVALID", "zero")
def _(crate, sidecar):
    set_prop(entity(crate, ACT), "prov_event_seq_first", 0)


@case("DANGLING_REF", "has-part")
def _(crate, sidecar):
    entity(crate, "./")["hasPart"].append({"@id": "#nowhere"})


@case("DANGLING_REF", "conforms-to")
def _(crate, sidecar):
    entity(crate, "./")["conformsTo"].append({"@id": "https://example.invalid/not-in-the-crate"})


@case("DANGLING_REF", "action-object")
def _(crate, sidecar):
    entity(crate, ACT)["object"] = [{"@id": "#gone"}]


@case("DANGLING_REF", "descriptor-about", extra=("DESCRIPTOR_ABOUT",))
def _(crate, sidecar):
    entity(crate, "ro-crate-metadata.json")["about"] = {"@id": "./other/"}


@case("ACTION_FIELD_MISSING", "instrument")
def _(crate, sidecar):
    del entity(crate, ACT)["instrument"]


@case("ACTION_FIELD_MISSING", "start-time")
def _(crate, sidecar):
    del entity(crate, ACT)["startTime"]


@case("ACTION_FIELD_MISSING", "result-empty")
def _(crate, sidecar):
    entity(crate, ACT)["result"] = []


@case("ACTION_INSTRUMENT_TYPE", "instrument-is-a-dataset")
def _(crate, sidecar):
    entity(crate, ACT)["instrument"] = {"@id": OUT}


@case("ACTION_TIME_INVALID", "words")
def _(crate, sidecar):
    entity(crate, ACT)["startTime"] = "yesterday"


@case("ACTION_TIME_INVALID", "month-13")
def _(crate, sidecar):
    entity(crate, ACT)["endTime"] = "2026-13-45T25:61:61Z"


@case("ACTION_TIME_INVALID", "offset-instead-of-z")
def _(crate, sidecar):
    entity(crate, ACT)["endTime"] = "2026-12-23T10:00:00+00:00"


@case("ACTION_TIME_ORDER", "end-before-start")
def _(crate, sidecar):
    action = entity(crate, "#act-toy_live_fetch")  # the one stage with a duration
    action["startTime"], action["endTime"] = action["endTime"], action["startTime"]


@case("OUTPUT_HASH_MISSING", "no-identifier")
def _(crate, sidecar):
    del entity(crate, OUT)["identifier"]


@case("OUTPUT_HASH_MISSING", "only-a-md5")
def _(crate, sidecar):
    entity(crate, OUT)["identifier"] = [{"@type": "PropertyValue", "name": "md5", "value": "0" * 32}]


@case("HASH_FORMAT", "upper-case")
def _(crate, sidecar):
    entity(crate, OUT)["identifier"][0]["value"] = "A" * 64


@case("HASH_FORMAT", "too-short")
def _(crate, sidecar):
    entity(crate, PIN)["identifier"][0]["value"] = "a" * 63


@case("PIN_FIELD_MISSING", "retrieval-date")
def _(crate, sidecar):
    del entity(crate, PIN)["sdDatePublished"]


@case("PIN_FIELD_MISSING", "hash")
def _(crate, sidecar):
    del entity(crate, PIN)["identifier"]


@case("PIN_DATE_INVALID", "month-99")
def _(crate, sidecar):
    entity(crate, PIN)["sdDatePublished"] = "2026-99-99"


@case("PIN_DATE_INVALID", "not-a-string")
def _(crate, sidecar):
    entity(crate, PIN)["sdDatePublished"] = 20261223


@pytest.mark.parametrize("letter", ["C", "D", "U"])
def test_a_closed_class_pin_with_content_is_refused(built, letter):
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    pin = entity(crate, PIN)
    set_prop(pin, "licence_class", letter)
    pin["contentUrl"] = PIN + "/file"
    assert {i.code for i in validate_run_crate(crate, sidecar)} == {"PIN_CONTENT_EXPORTED"}


@case("PIN_CONTENT_EXPORTED", "class-c-with-content-url")
def _(crate, sidecar):
    pin = entity(crate, PIN)
    set_prop(pin, "licence_class", "C")
    pin["contentUrl"] = PIN + "/file"


@case("SIDECAR_MISSING", "not-listed")
def _(crate, sidecar):
    drop(crate, SIDECAR_NAME)
    entity(crate, "./")["hasPart"] = [p for p in entity(crate, "./")["hasPart"] if p["@id"] != SIDECAR_NAME]


@case("SIDECAR_MISSING", "listed-without-a-hash")
def _(crate, sidecar):
    del entity(crate, SIDECAR_NAME)["identifier"]


@case("SIDECAR_INVALID", "absent-is-a-string")
def _(crate, sidecar):
    sidecar["absent"] = "x"
    rehash(crate, sidecar)


@case("SIDECAR_INVALID", "sidecar-is-a-list")
def _(crate, sidecar):
    return crate, ["not", "an", "object"]


@case("SIDECAR_HASH_MISMATCH", "edited-after-hashing")
def _(crate, sidecar):
    sidecar["ledger"]["spent"] += 1


@case("SIDECAR_NOTICE_MISSING", "notice-replaced")
def _(crate, sidecar):
    sidecar["notice"] = "Trust me."
    rehash(crate, sidecar)


@case("ABSENT_AS_ACTION", "denied-stage-as-action")
def _(crate, sidecar):
    clone = copy.deepcopy(entity(crate, "#act-toy_live_fetch"))
    clone["@id"] = "#act-toy_gpu_predict"
    crate["@graph"].append(clone)


@case("ACTION_MISSING", "action-removed")
def _(crate, sidecar):
    drop(crate, "#act-toy_permutation_null")
    entity(crate, "./")["mentions"] = [m for m in entity(crate, "./")["mentions"] if m["@id"] != "#act-toy_permutation_null"]


@case("RUN_ID_MISMATCH", "sidecar-names-another-run")
def _(crate, sidecar):
    sidecar["run"]["run_id"] = "run_other"
    rehash(crate, sidecar)


@case("INPUT_HASH_EXPORTED", "key-on-an-action")
def _(crate, sidecar):
    entity(crate, ACT)["input_hash"] = "a" * 64


@case("INPUT_HASH_EXPORTED", "property-value-name")
def _(crate, sidecar):
    set_prop(entity(crate, ACT), "input_hash", "a" * 64)


@case("INPUT_HASH_EXPORTED", "key-in-the-sidecar")
def _(crate, sidecar):
    sidecar["stages"][0]["input_hash"] = "a" * 64
    rehash(crate, sidecar)


@case("SENSITIVE_STRING", "email-in-the-description")
def _(crate, sidecar):
    entity(crate, "./")["description"] += " " + EMAIL


@case("SENSITIVE_STRING", "token-in-the-sidecar")
def _(crate, sidecar):
    sidecar["run"]["note"] = TOKEN
    rehash(crate, sidecar)


@pytest.mark.parametrize("code,mutate,expected", CASES)
def test_each_broken_rule_gets_exactly_its_own_code(built, code, mutate, expected):
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    replaced = mutate(crate, sidecar)
    if replaced is not None:
        crate, sidecar = replaced
    issues = validate_run_crate(crate, sidecar)
    assert {i.code for i in issues} == expected, [i.to_dict() for i in issues]
    assert all(isinstance(i, Issue) and i.path and i.message for i in issues)


def test_every_issue_code_in_the_source_has_a_negative_test_and_the_other_way_round():
    tested = {param.values[0] for param in CASES} | {"FILE_UNREADABLE"}
    assert issue_codes_in_source() == tested and len(tested) == 36


def test_the_scanner_that_lists_issue_codes_does_find_the_codes_it_should():
    codes = issue_codes_in_source()
    assert {"NOT_AN_OBJECT", "HASH_FORMAT", "PIN_FIELD_MISSING", "OUTPUT_HASH_MISSING", "FILE_UNREADABLE"} <= codes
    assert all(c.isupper() or "_" in c for c in codes)


def test_the_untouched_example_crate_has_no_issues_and_the_sidecar_matches_its_hash(built):
    crate, sidecar = built
    assert validate_run_crate(crate, sidecar) == [] and validate_run_crate(crate) == []
    assert validate_run_crate(crate, sidecar, sidecar_bytes=dump_json(sidecar).encode("utf-8")) == []


def test_the_sidecar_bytes_are_what_gets_hashed_when_they_are_given(built):
    crate, sidecar = built
    changed = (dump_json(sidecar) + " ").encode("utf-8")
    assert [i.code for i in validate_run_crate(crate, sidecar, sidecar_bytes=changed)] == ["SIDECAR_HASH_MISMATCH"]


@pytest.mark.parametrize("version", sorted(CONTEXTS))
def test_the_example_validates_under_every_supported_ro_crate_version(version):
    crate, sidecar = build_run_crate(example_record(), ro_crate_version=version)
    assert validate_run_crate(crate, sidecar) == []


def test_a_crate_for_a_run_without_events_or_with_withheld_pins_validates():
    record = example_record()
    record["resource_pins"][0]["url"] = None
    crate, sidecar = build_run_crate(record)
    assert validate_run_crate(crate, sidecar) == []


def test_issues_are_dataclasses_with_a_dict_form():
    issue = Issue("DANGLING_REF", "./.hasPart", "x is not an entity of the crate")
    assert issue.to_dict() == {"code": "DANGLING_REF", "path": "./.hasPart", "message": "x is not an entity of the crate"}
    with pytest.raises(AttributeError):
        issue.code = "OTHER"


def test_issue_paths_and_messages_never_echo_an_address_or_a_credential(built):
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    entity(crate, "./")["hasPart"].append({"@id": EMAIL})
    crate["@graph"].append({"@id": TOKEN, "@type": "Thing", "name": EMAIL})
    crate["@graph"].append({"@id": TOKEN, "@type": "Thing"})
    issues = validate_run_crate(crate, sidecar)
    text = json.dumps([i.to_dict() for i in issues])
    assert {"DANGLING_REF", "DUPLICATE_ID", "SENSITIVE_STRING"} <= {i.code for i in issues}
    assert EMAIL not in text and TOKEN not in text and WITHHELD in text


def test_validate_crate_dir_accepts_what_write_run_crate_wrote(built, tmp_path):
    record = example_record()
    write_run_crate(tmp_path / "crate", record)
    assert validate_crate_dir(tmp_path / "crate") == [] and validate_crate_dir(str(tmp_path / "crate")) == []


def test_validate_crate_dir_hashes_the_raw_sidecar_bytes(tmp_path):
    write_run_crate(tmp_path, example_record())
    sidecar_path = tmp_path / SIDECAR_NAME
    sidecar_path.write_bytes(sidecar_path.read_bytes() + b"\n")
    assert [i.code for i in validate_crate_dir(tmp_path)] == ["SIDECAR_HASH_MISMATCH"]


def test_validate_crate_dir_reports_missing_or_unreadable_files(tmp_path):
    assert [i.code for i in validate_crate_dir(tmp_path / "does-not-exist")] == ["FILE_UNREADABLE"]
    write_run_crate(tmp_path / "a", example_record())
    (tmp_path / "a" / SIDECAR_NAME).unlink()
    assert [i.code for i in validate_crate_dir(tmp_path / "a")] == ["FILE_UNREADABLE"]
    write_run_crate(tmp_path / "b", example_record())
    (tmp_path / "b" / "ro-crate-metadata.json").write_text("{not json", encoding="utf-8")
    assert [i.code for i in validate_crate_dir(tmp_path / "b")] == ["FILE_UNREADABLE"]
    write_run_crate(tmp_path / "c", example_record())
    (tmp_path / "c" / SIDECAR_NAME).write_bytes(b"\xff\xfe not utf-8")
    assert [i.code for i in validate_crate_dir(tmp_path / "c")] == ["FILE_UNREADABLE"]


def test_validate_crate_dir_survives_files_nested_far_too_deeply(tmp_path):
    write_run_crate(tmp_path, example_record())
    (tmp_path / SIDECAR_NAME).write_text("[" * 200_000, encoding="utf-8")
    assert [i.code for i in validate_crate_dir(tmp_path)] == ["FILE_UNREADABLE"]
    (tmp_path / "ro-crate-metadata.json").write_text("[" * 200_000, encoding="utf-8")
    assert [i.code for i in validate_crate_dir(tmp_path)] == ["FILE_UNREADABLE"]


def test_validate_crate_dir_flags_a_sidecar_file_that_is_not_an_object(tmp_path):
    write_run_crate(tmp_path, example_record())
    (tmp_path / SIDECAR_NAME).write_text("[1, 2]", encoding="utf-8")
    assert "SIDECAR_INVALID" in [i.code for i in validate_crate_dir(tmp_path)]


def random_json(rng, depth=0):
    kind = rng.randrange(8 if depth < 4 else 5)
    if kind == 0:
        return None
    if kind == 1:
        return rng.choice([True, False])
    if kind == 2:
        return rng.randrange(-5, 2000)
    if kind == 3:
        return rng.choice(["", "x", "./", "#act-x", "2026-12-23", "sha256", NOTICE, "udp-run-sidecar.json", "a" * 64])
    if kind == 4:
        return rng.random() * 10
    if kind == 5:
        return [random_json(rng, depth + 1) for _ in range(rng.randrange(4))]
    return {rng.choice(["@id", "@type", "name", "identifier", "value", "x", "object", "result", "instrument", "hasPart", "mentions", "additionalProperty"]):
            random_json(rng, depth + 1) for _ in range(rng.randrange(4))}


def paths_of(value, prefix=()):
    """Every path to a value inside nested dicts and lists, the root included."""
    yield prefix
    if isinstance(value, dict):
        for key, item in value.items():
            yield from paths_of(item, prefix + (key,))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from paths_of(item, prefix + (i,))


@pytest.mark.parametrize("seed", range(60))
def test_random_damage_to_a_valid_crate_never_raises_and_always_returns_issues(built, seed):
    rng = random.Random(seed)
    crate, sidecar = copy.deepcopy(built[0]), copy.deepcopy(built[1])
    for _ in range(rng.randrange(1, 4)):
        target = rng.choice(["crate", "sidecar"])
        document = crate if target == "crate" else sidecar
        path = rng.choice([p for p in paths_of(document) if p])
        holder = document
        for step in path[:-1]:
            holder = holder[step]
        if rng.random() < 0.3 and isinstance(holder, dict):
            del holder[path[-1]]
        else:
            holder[path[-1]] = random_json(rng)
    issues = validate_run_crate(crate, sidecar)
    assert all(isinstance(i, Issue) and i.code.isupper() for i in issues)


@pytest.mark.parametrize("seed", range(40))
def test_arbitrary_json_as_crate_and_sidecar_never_raises(seed):
    rng = random.Random(1000 + seed)
    crate = {"@context": rng.choice(list(CONTEXTS.values()) + [None, 5]), "@graph": [random_json(rng) for _ in range(rng.randrange(6))]}
    issues = validate_run_crate(crate if rng.random() < 0.8 else random_json(rng), random_json(rng) if rng.random() < 0.7 else None)
    assert all(isinstance(i, Issue) for i in issues)


def test_hypothesis_arbitrary_documents_never_raise():
    hypothesis = pytest.importorskip("hypothesis")
    strategies = pytest.importorskip("hypothesis.strategies")
    leaf = strategies.none() | strategies.booleans() | strategies.integers(min_value=-5, max_value=10**6) | strategies.text(max_size=12)
    keys = strategies.sampled_from(["@id", "@type", "x", "name", "result", "object"])
    values = strategies.recursive(
        leaf, lambda inner: strategies.lists(inner, max_size=4) | strategies.dictionaries(keys, inner, max_size=4), max_leaves=20)

    @hypothesis.given(values, values)
    def check(crate, sidecar):
        issues = validate_run_crate(crate, sidecar)
        assert all(isinstance(i, Issue) for i in issues)

    check()
