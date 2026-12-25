"""SX1 and SX2 records: the board run request split, stage tokens, run policy hash (IFC02 adapters AD16, AD17, AD18; themes TH02, TH11, TH24; rows
IF02-082, IF02-085, IF02-091, IF02-097, IF02-098, IF02-102, IF02-104).

`genoarch_schema.RunRequest` has no case id, alpha or as-of rule; those live in the hashed run policy of SX1. A board request is split into the model part
(validated
by the shipped model) and the side part that goes to the policy. Provider names for bring-your-own-key resources come from a table the caller passes in; a
secret is never
read, copied or stored. Stage labels (`4c`, `6`, `9`) become Tokens only through a register that the caller passes in: none is invented here.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from genoarch_schema import ResolveWith, RunRequest
from pydantic import ValidationError

from .codes import HandoffRefusal
from .hashes import policy_hash
from .picks import default_assumed

MODEL_FIELDS = ("governance_id", "profile_hash", "stages", "knowledge_asof", "ceiling_credits")
SIDE_FIELDS = ("case_id", "asof_rule", "allow_approximate", "alpha")


@default_assumed("TH24")
def split_run_request(board: Mapping[str, Any], provider_of: Mapping[str, str]) -> tuple[RunRequest, dict[str, Any]]:
    """A board run request as the shipped `RunRequest` and the side fields for the run policy. DEFAULT_ASSUMED TH24.

    `byok` entries are read for their `resource_id` only; the provider name comes from `provider_of`, and a resource without a provider is `HR-RUN-SPLIT`.
    Any other
    field of an entry (a key, a token) is not copied. The model refuses a bad value without echoing it.
    """
    model = {key: board[key] for key in MODEL_FIELDS if key in board}
    providers = []
    for entry in board.get("byok", []) or []:
        resource = entry.get("resource_id") if isinstance(entry, Mapping) else None
        if resource not in provider_of:
            raise HandoffRefusal("HR-RUN-SPLIT")
        providers.append(provider_of[resource])
    model["byok"] = sorted(set(providers))
    try:
        request = RunRequest.model_validate(model)
    except ValidationError:
        raise HandoffRefusal("HR-RUN-SPLIT") from None
    return request, {key: board[key] for key in SIDE_FIELDS if key in board}


def stage_tokens(labels: Iterable[str], registry: Mapping[str, str]) -> list[str]:
    """Stage labels as Tokens through the caller's register. A label with no entry, or an entry that is not a Token, raises `HR-STAGE-TOKEN`.

    The Token pattern is the shipped one: a candidate is checked by building a `ResolveWith` (whose action is a Token), so no pattern is copied here.
    """
    tokens: list[str] = []
    for label in labels:
        token = registry.get(label)
        if token is None:
            raise HandoffRefusal("HR-STAGE-TOKEN")
        try:
            ResolveWith(action=token)
        except ValidationError:
            raise HandoffRefusal("HR-STAGE-TOKEN") from None
        tokens.append(token)
    return tokens


def run_policy_hash(policy: Mapping[str, Any]) -> str:
    """The bare 64-hex hash of a run policy (the policy name is not hashed), by the one canonical function of the workflow engine."""
    return policy_hash(dict(policy))


__all__ = ["MODEL_FIELDS", "SIDE_FIELDS", "run_policy_hash", "split_run_request", "stage_tokens"]
