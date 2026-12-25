"""Closed vocabularies for the model registry, the gate and the envelopes.

The licence vocabulary (`LicenceClass`, `Cost`, `CommercialUse`) repeats the member names and values of IMP03's `genoarch_resources.enums`
(tests/test_vocab.py checks them against a fixed list), so that a register row and a registry entry say the same thing in the same words.
The reason codes start from SL06 section 4.6 (`licence_forbids`, `nc_attestation_required`, `byok_missing`, `terms_required`); the other codes and
actions are this module's proposals and are listed as such in `PROPOSED_REASON_CODES` and `PROPOSED_ACTIONS`.

All enumerations are string-valued and `str(member)` is the value on every Python version (`enum.StrEnum` needs 3.11).
"""
from enum import Enum
from typing import Dict, Optional, Tuple


class _StrEnum(str, Enum):
    """String enumeration whose ``str()`` is its value."""

    def __str__(self) -> str:
        return str(self.value)


class ModelKind(_StrEnum):
    """How the model or service is reached. `open_weights` means weights that can be downloaded and self-hosted, gated or not (see `GatingKind`)."""

    OPEN_WEIGHTS = "open_weights"
    KEYED_API = "keyed_api"
    WEB_UI_ONLY = "web_ui_only"
    PLUGIN = "plugin"
    HOSTED_GATEWAY = "hosted_gateway"
    PRECOMPUTED_TABLE = "precomputed_table"  # MODEL01 addition: AlphaMissense has no weights and no API, only a downloadable table (A2 section 2.1)


class AuthKind(_StrEnum):
    NONE = "none"
    HF_TOKEN = "hf_token"
    HF_TOKEN_GATED = "hf_token_gated"
    API_KEY = "api_key"
    WEB_ACCOUNT = "web_account"
    CLOUD_CREDENTIALS = "cloud_credentials"
    UNVERIFIED = "unverified"


class LicenceClass(_StrEnum):
    """What the terms allow, in the vocabulary of IMP03 `enums.LicenceClass`."""

    OPEN_CC0 = "OPEN_CC0"
    OPEN_CC_BY = "OPEN_CC_BY"
    OPEN_ATTRIBUTION_OTHER = "OPEN_ATTRIBUTION_OTHER"
    OPEN_SHAREALIKE = "OPEN_SHAREALIKE"
    NONCOMMERCIAL_ONLY = "NONCOMMERCIAL_ONLY"
    ACADEMIC_ONLY = "ACADEMIC_ONLY"
    RESTRICTED_DUA = "RESTRICTED_DUA"
    PAID = "PAID"
    UNKNOWN = "UNKNOWN"

    @property
    def platform_class(self) -> str:
        """The A10 section 4.1 / SF5 section 4.2 letter: A public domain, B attribution, C share-alike, D restricted, U unresolved."""
        return _PLATFORM_CLASS[self]


_PLATFORM_CLASS: Dict[LicenceClass, str] = {
    LicenceClass.OPEN_CC0: "A",
    LicenceClass.OPEN_CC_BY: "B",
    LicenceClass.OPEN_ATTRIBUTION_OTHER: "B",
    LicenceClass.OPEN_SHAREALIKE: "C",
    LicenceClass.NONCOMMERCIAL_ONLY: "D",
    LicenceClass.ACADEMIC_ONLY: "D",
    LicenceClass.RESTRICTED_DUA: "D",
    LicenceClass.PAID: "D",
    LicenceClass.UNKNOWN: "U",
}

# Classes whose terms bind or limit who may use or receive the material (the same set as IMP03 `RESTRICTED_CLASSES`).
RESTRICTED_CLASSES = frozenset(
    {LicenceClass.NONCOMMERCIAL_ONLY, LicenceClass.ACADEMIC_ONLY, LicenceClass.RESTRICTED_DUA, LicenceClass.PAID, LicenceClass.UNKNOWN}
)


class Cost(_StrEnum):
    FREE = "FREE"
    FREE_REGISTRATION = "FREE_REGISTRATION"
    FREE_ACADEMIC = "FREE_ACADEMIC"
    PAID = "PAID"
    UNKNOWN = "UNKNOWN"


class CommercialUse(_StrEnum):
    YES = "YES"
    NO = "NO"
    NEEDS_LICENCE = "NEEDS_LICENCE"
    UNKNOWN = "UNKNOWN"


class MayCall(_StrEnum):
    """A2 section 1 column "Hosted platform may call for end users?". `UNVERIFIED` keeps its capitals because the plan files write it that way."""

    YES = "yes"
    NO = "no"
    CONDITIONAL = "conditional"
    UNVERIFIED = "UNVERIFIED"


class QuotaState(_StrEnum):
    STATED = "stated"  # the source gives the text in `Quota.text`
    NOT_PUBLISHED = "not_published"  # the source says no numbers are published
    NOT_APPLICABLE = "not_applicable"  # self-hosted or a downloadable file: nobody meters it
    UNVERIFIED = "unverified"  # a text is on record but rests on a secondary source, or the source could not be read


class GatingKind(_StrEnum):
    NONE = "none"
    HUB_GATE_AUTO = "hub_gate_auto"  # Hugging Face gated=auto: access follows once the signed-in owner accepts the terms in the Hub UI
    TERMS_ACCEPTANCE = "terms_acceptance"  # a personal acceptance of terms at the provider (Kaggle, Hub or a web form)
    ACCESS_REQUEST = "access_request"  # weights granted by the provider on request
    UNVERIFIED = "unverified"


class RevisionPolicy(_StrEnum):
    HUB_COMMIT_AT_DOWNLOAD = "hub_commit_at_download"  # the Hub tools give no commit hash (DS04), so the commit is pinned at the first download
    RELEASE_TAG = "release_tag"
    PROVIDER_MODEL_ID = "provider_model_id"
    DATASET_VERSION = "dataset_version"
    UNVERIFIED = "unverified"


class RuleCode(_StrEnum):
    """The rules the gate knows. An entry lists the rules that apply to it; the gate evaluates each and takes the most restrictive outcome."""

    BLOCKED_AS_BACKEND = "blocked_as_backend"
    HAND_OFF_ONLY = "hand_off_only"
    NC_ORG_ONLY = "nc_org_only"
    BYOK_REQUIRED = "byok_required"
    PER_USER_TERMS = "per_user_terms"
    GATE_OWNER_ACCEPT = "gate_owner_accept"
    TERMS_REVIEW = "terms_review"
    HAI_DEF_FLOW_DOWN = "hai_def_flow_down"
    NO_CLINICAL = "no_clinical"
    NO_ML_TRAINING_ON_OUTPUT = "no_ml_training_on_output"
    NO_CACHE_OUTPUT = "no_cache_output"
    NO_DOCKING_FEED = "no_docking_feed"
    PAID_TIER_REQUIRED = "paid_tier_required"


# Rules that can end a platform call outright, and rules that only ask for something to be done first.
BLOCKING_RULES = frozenset({RuleCode.BLOCKED_AS_BACKEND, RuleCode.HAND_OFF_ONLY})
GATING_RULES = frozenset(
    {
        RuleCode.NC_ORG_ONLY,
        RuleCode.BYOK_REQUIRED,
        RuleCode.PER_USER_TERMS,
        RuleCode.GATE_OWNER_ACCEPT,
        RuleCode.TERMS_REVIEW,
        RuleCode.HAI_DEF_FLOW_DOWN,
        RuleCode.PAID_TIER_REQUIRED,
    }
)


class Verdict(_StrEnum):
    """Gate outcome. Order of restrictiveness: allow < conditional < needs_human < deny."""

    ALLOW = "allow"
    CONDITIONAL = "conditional"
    NEEDS_HUMAN = "needs_human"
    DENY = "deny"

    @property
    def rank(self) -> int:
        return _VERDICT_RANK[self]


_VERDICT_RANK: Dict[Verdict, int] = {Verdict.ALLOW: 0, Verdict.CONDITIONAL: 1, Verdict.NEEDS_HUMAN: 2, Verdict.DENY: 3}


class CallMode(_StrEnum):
    PLATFORM_CALL = "platform_call"  # the platform itself calls the model for an end user
    HAND_OFF = "hand_off"  # the platform prepares an input and links out; the researcher runs it under their own account
    OWNER_OWN_USE = "owner_own_use"  # the owner uses the model personally, outside the platform


class OperatorKind(_StrEnum):
    """SL06 section 4.9 `operator_profile`."""

    NON_COMMERCIAL_INDIVIDUAL = "non_commercial_individual"
    NON_COMMERCIAL_ORG = "non_commercial_org"
    COMMERCIAL = "commercial"


class OrgType(_StrEnum):
    """SL06 section 4.9 `org_type_attested`."""

    ACADEMIC = "academic"
    NONPROFIT = "nonprofit"
    GOVERNMENT = "government"
    COMMERCIAL = "commercial"
    NONE = "none"


NC_QUALIFYING_ORG_TYPES = frozenset({OrgType.ACADEMIC, OrgType.NONPROFIT, OrgType.GOVERNMENT})


class Funding(_StrEnum):
    """SL06 section 4.9 funding of the run: free credits, a promotion, or purchased credits."""

    FREE = "free"
    PROMO = "promo"
    PURCHASED = "purchased"


class CredentialKind(_StrEnum):
    NONE = "none"
    SESSION_USER_KEY = "session_user_key"  # SF2 section 4.4 M1: the user's own key, held in memory for one session
    PLATFORM_HELD = "platform_held"  # a key the platform owns (for example its paid Gemini project)


class Actor(_StrEnum):
    USER = "user"
    OWNER = "owner"
    PLATFORM = "platform"


class ReasonCode(_StrEnum):
    OK = "ok"
    # SL06 section 4.6
    LICENCE_FORBIDS = "licence_forbids"
    NC_ATTESTATION_REQUIRED = "nc_attestation_required"
    BYOK_MISSING = "byok_missing"
    TERMS_REQUIRED = "terms_required"
    # proposed here
    HAND_OFF_ONLY = "hand_off_only"
    OUTPUT_NOT_CACHEABLE = "output_not_cacheable"
    DOWNSTREAM_USE_BARRED = "downstream_use_barred"
    CLINICAL_FRAMING_BARRED = "clinical_framing_barred"
    MEDICAL_DEVICE_FRAMING_BARRED = "medical_device_framing_barred"
    ML_TRAINING_ON_OUTPUT_BARRED = "ml_training_on_output_barred"
    PATIENT_DATA_BARRED = "patient_data_barred"
    GATE_NOT_ACCEPTED = "gate_not_accepted"
    TERMS_UNREAD = "terms_unread"
    OWNER_DECISION_REQUIRED = "owner_decision_required"
    PAID_TIER_REQUIRED = "paid_tier_required"
    UNKNOWN_MODEL = "unknown_model"
    MODEL_UNAVAILABLE = "model_unavailable"


SL06_REASON_CODES = frozenset(
    {ReasonCode.LICENCE_FORBIDS, ReasonCode.NC_ATTESTATION_REQUIRED, ReasonCode.BYOK_MISSING, ReasonCode.TERMS_REQUIRED}
)
PROPOSED_REASON_CODES = frozenset(set(ReasonCode) - SL06_REASON_CODES - {ReasonCode.OK})


class ActionName(_StrEnum):
    """`resolves_with` actions. The first three are SL06's (and are in IMP01's `KNOWN_RESOLVE_ACTIONS`); the rest are proposals."""

    ADD_BYOK_KEY = "add_byok_key"
    ATTEST_ORG_TYPE = "attest_org_type"
    ACCEPT_TERMS = "accept_terms"
    OWNER_ACCEPT_GATE = "owner_accept_gate"
    OWNER_REVIEW_TERMS = "owner_review_terms"
    OWNER_DECIDE = "owner_decide"
    OWNER_ENABLE_PAID_TIER = "owner_enable_paid_tier"
    USE_HAND_OFF = "use_hand_off"


SL06_ACTIONS = frozenset({ActionName.ADD_BYOK_KEY, ActionName.ATTEST_ORG_TYPE, ActionName.ACCEPT_TERMS})
PROPOSED_ACTIONS = frozenset(set(ActionName) - SL06_ACTIONS)


class ResponseStatus(_StrEnum):
    """The three abstentions of the brief plus the one success value."""

    OK = "OK"
    ABSTAINED_MODEL_UNAVAILABLE = "ABSTAINED_MODEL_UNAVAILABLE"
    BLOCKED_BY_LICENCE = "BLOCKED_BY_LICENCE"
    NEEDS_USER_KEY = "NEEDS_USER_KEY"


ABSTENTION_STATUSES: Tuple[ResponseStatus, ...] = (
    ResponseStatus.ABSTAINED_MODEL_UNAVAILABLE,
    ResponseStatus.BLOCKED_BY_LICENCE,
    ResponseStatus.NEEDS_USER_KEY,
)

# Branch names and floating labels a model revision must never be (the plan files require a pinned revision, never `main`).
FORBIDDEN_REVISIONS = frozenset({"main", "master", "latest", "head", "trunk", "dev", "develop", "nightly", "stable"})


def revision_problem(value: str) -> Optional[str]:
    """Why `value` cannot be a model revision, or `None` when it can. A branch name or a floating label is never a revision."""
    lowered = value.strip().lower()
    if not lowered:
        return "the revision is empty"
    if lowered in FORBIDDEN_REVISIONS or lowered.endswith("/main") or lowered.startswith("refs/heads/"):
        return "a model revision must not be a branch name or a floating label"
    return None
