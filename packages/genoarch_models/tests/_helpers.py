"""Builders shared by the tests."""
from typing import Any, Dict, Optional

from genoarch_models import (
    CallMode,
    CredentialKind,
    EndUserContext,
    LocalTableTransport,
    OperatorKind,
    OperatorProfile,
    OrgType,
    ReplayTransport,
    SessionUserKey,
    get_adapter,
    get_registry,
    load_fixture,
)

CANARY = "CANARY_KEY_DO_NOT_USE_7f3a9c"  # a synthetic stand-in: it is not a key of any service
TODAY = "2026-12-23"
HAI_DEF_DECISION = "od_039_hai_def_terms_and_indemnity"
FIXTURE_REVISION = "0" * 40


def all_ids():
    return tuple(get_registry().ids())


def operator(**kwargs: Any) -> OperatorProfile:
    kwargs.setdefault("kind", OperatorKind.NON_COMMERCIAL_ORG)
    return OperatorProfile(**kwargs)


def context(**kwargs: Any) -> EndUserContext:
    return EndUserContext(**kwargs)


def full_operator(**overrides: Any) -> OperatorProfile:
    """An operator whose owner has recorded every gate, review and decision, with the paid tier on."""
    data: Dict[str, Any] = {
        "kind": OperatorKind.NON_COMMERCIAL_ORG,
        "gates_accepted": frozenset(all_ids()),
        "terms_reviewed": frozenset(all_ids()),
        "decisions": frozenset({HAI_DEF_DECISION}),
        "gemini_paid_tier": True,
    }
    data.update(overrides)
    return OperatorProfile(**data)


def resolved_context(**overrides: Any) -> EndUserContext:
    """A context in which an academic user holds their own session key, accepted the passed-on terms and declares no patient data."""
    data: Dict[str, Any] = {
        "call_mode": CallMode.PLATFORM_CALL,
        "org_type_attested": OrgType.ACADEMIC,
        "credential": CredentialKind.SESSION_USER_KEY,
        "accepted_terms": frozenset({"hai_def_flow_down"}),
        "patient_derived_input": False,
        "eea_ch_uk": False,
    }
    data.update(overrides)
    return EndUserContext(**data)


def example(name: str) -> Dict[str, Any]:
    return dict(load_fixture("example_inputs.synthetic.json")["inputs"][name])


def entry(model_id: str):
    return get_registry().get(model_id)


def raw_registry() -> Dict[str, Any]:
    import json

    from genoarch_models.registry import MODELS_FILE

    return json.loads(MODELS_FILE.read_text(encoding="utf-8"))


def find_entry(raw: Dict[str, Any], model_id: str) -> Optional[Dict[str, Any]]:
    for item in raw["entries"]:
        if item["id"] == model_id:
            return item
    return None


def clean_context(**overrides: Any) -> EndUserContext:
    """A context that declares no patient data and no EEA, Switzerland or UK users (the declarations the open-weights gates look for)."""
    data: Dict[str, Any] = {"patient_derived_input": False, "eea_ch_uk": False}
    data.update(overrides)
    return EndUserContext(**data)


def cellgemma_ok():
    """An OK CellGemma response from the replay transport (SYNTHETIC)."""
    return get_adapter("cellgemma").call(
        example("cellgemma"), operator=operator(), context=clean_context(), retrieval_date=TODAY,
        transport=ReplayTransport.from_fixture("cellgemma.synthetic.json"), model_revision=FIXTURE_REVISION, synthetic=True,
    )


def cellgemma_unavailable():
    """An ABSTAINED_MODEL_UNAVAILABLE CellGemma response: the default guarded transport refuses."""
    return get_adapter("cellgemma").call(
        example("cellgemma"), operator=operator(), context=clean_context(), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True,
    )


def alphagenome_needs_key():
    """A NEEDS_USER_KEY response: the owner recorded a reading of the terms and the user attested an academic body, but holds no key."""
    return get_adapter("alphagenome").call(
        example("alphagenome"), operator=operator(terms_reviewed=frozenset({"alphagenome2_api"})),
        context=clean_context(org_type_attested=OrgType.ACADEMIC), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True,
    )


def alphagenome_blocked():
    """A BLOCKED_BY_LICENCE response: a commercial operator may not use the non-commercial API."""
    return get_adapter("alphagenome").call(
        example("alphagenome"), operator=operator(kind=OperatorKind.COMMERCIAL), context=clean_context(org_type_attested=OrgType.ACADEMIC),
        retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True,
    )


def secret_like() -> Dict[str, str]:
    """One plainly synthetic string per hygiene screen, built at run time so that no file of the package contains a literal of that shape."""
    return {
        "hub_token": "hf_" + "A" * 24,
        "google_api_key": "AIza" + "b" * 24,
        "openai_style_key": "sk-" + "c" * 20,
        "github_token": "ghp_" + "d" * 24,
        "bearer_header": "Bearer " + "e" * 20,
        "private_key_block": "-----BEGIN " + "PRIVATE KEY-----",
        "aws_access_key": "AKIA" + "F" * 16,
        "email_address": "someone" + "@" + "example.org",
        "url_with_credentials": "x" + "://" + "user" + ":" + "pw" + "@" + "host",
    }


ADAPTER_NAMES = ("cellgemma", "alphagenome", "medgemma", "alphamissense", "alphafold_server")
CALLABLE_NAMES = ("cellgemma", "alphagenome", "medgemma", "alphamissense")  # the adapters that send something over a transport


def ready(name: str) -> Dict[str, Any]:
    """The keyword arguments of an `adapter.call` that the gate allows and a SYNTHETIC replay answers. Each call builds a fresh transport and key."""
    if name == "cellgemma":
        return {"raw_input": example("cellgemma"), "operator": operator(), "context": clean_context(),
                "transport": ReplayTransport.from_fixture("cellgemma.synthetic.json")}
    if name == "alphagenome":
        return {"raw_input": example("alphagenome"), "operator": full_operator(), "context": resolved_context(),
                "credential": SessionUserKey("example_provider", CANARY), "transport": ReplayTransport.from_fixture("alphagenome.synthetic.json")}
    if name == "medgemma":
        return {"raw_input": example("medgemma_hpo"), "operator": full_operator(), "context": clean_context(accepted_terms=frozenset({"hai_def_flow_down"})),
                "transport": ReplayTransport.from_fixture("medgemma.synthetic.json")}
    if name == "alphamissense":
        return {"raw_input": example("alphamissense"), "operator": operator(), "context": clean_context(), "transport": LocalTableTransport.from_fixture()}
    if name == "alphafold_server":
        return {"raw_input": example("alphafold_server"), "operator": operator(),
                "context": EndUserContext(call_mode=CallMode.HAND_OFF, org_type_attested=OrgType.ACADEMIC, patient_derived_input=False, eea_ch_uk=False)}
    raise KeyError(name)


def run_ready(name: str, **overrides: Any):
    """Call the named adapter with its `ready` arguments, replacing any of them by keyword (`raw_input` included)."""
    kwargs = ready(name)
    kwargs.update(overrides)
    kwargs.setdefault("retrieval_date", TODAY)
    kwargs.setdefault("model_revision", FIXTURE_REVISION)
    kwargs.setdefault("synthetic", True)
    raw_input = kwargs.pop("raw_input")
    return get_adapter(name).call(raw_input, **kwargs)
