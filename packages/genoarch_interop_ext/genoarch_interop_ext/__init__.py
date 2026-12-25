"""genoarch_interop_ext: the interoperability leftovers of SF4 (work package IMP57), built on `genoarch_interop` and its siblings by import only.

* `casespec_upgrade`: the v1 to v2 CaseSpec upgrade rule (task 2). `hgvs_handoff`: the c. to g. hand-off record (task 4, partial).
* `crosswalk`: a pinned gene and disease crosswalk read from a fixture (task 5; licences UNVERIFIED).
* `api_contract`, `api_rules`, `api_diff`: the OpenAPI 3.1 document, problem documents, idempotency and credential rules, and the breaking-diff gate (task 9).
* `sdk`, `cli`: a document-driven client with an injected transport, and a command line (task 10, partial).
* `webhooks`: signing, verification, an endpoint registry, a delivery log and retries (task 11).
* `ro_crate`: the RO-Crate export target on top of `genoarch_prov` (task 12). `mme`, `tabular`: the MME and tab-separated serialisers (task 14).
* `notebook`: the notebook export with a lock file and no genotypes by default (task 15).

Owner decisions are built under the spec's recommended default and labelled DEFAULT_ASSUMED (`settings`). Research use only: nothing here interprets a person's
data; nothing reads the network or the clock; every refusal is a code with a fixed message.
"""

from ._version import __version__
from .api_contract import API_VERSION, PROFILES, build_document, dump_document, operations
from .api_diff import DiffReport, Finding, check_document, diff_documents
from .api_rules import IdempotencyStore, abstention_result, authorize, problem, refusal_problem, requires_session
from .casespec_upgrade import UPGRADE_CODES, UpgradeResult, upgrade_v1
from .crosswalk import Crosswalk, CrosswalkError
from .hgvs_handoff import HgvsHandoff, handoff_hgvs
from .mme import MmeExport, MmeRefused, prepare_mme_export
from .notebook import NotebookError, NotebookExport, build_notebook, check_notebook, dump_notebook, render_lock
from .ro_crate import RoCrateError, RoCrateExport, check_profile_versions, export_ro_crate
from .sdk import ApiError, Client, NetworkRefused, RefusingTransport, SdkError, check_server_version, poll_until, validate_import_locally
from .settings import CALLER_SET, DECISIONS, DEFAULT_ASSUMED, DEFAULT_SETTINGS, OptionNotBuilt, Settings
from .tabular import TabularExport, TabularRefused, render_tables
from .webhooks import Dispatcher, EndpointRegistry, WebhookRefused, build_event, sign, verify

__all__ = [
    "API_VERSION",
    "CALLER_SET",
    "DECISIONS",
    "DEFAULT_ASSUMED",
    "DEFAULT_SETTINGS",
    "PROFILES",
    "UPGRADE_CODES",
    "ApiError",
    "Client",
    "Crosswalk",
    "CrosswalkError",
    "DiffReport",
    "Dispatcher",
    "EndpointRegistry",
    "Finding",
    "HgvsHandoff",
    "IdempotencyStore",
    "MmeExport",
    "MmeRefused",
    "NetworkRefused",
    "NotebookError",
    "NotebookExport",
    "OptionNotBuilt",
    "RefusingTransport",
    "RoCrateError",
    "RoCrateExport",
    "SdkError",
    "Settings",
    "TabularExport",
    "TabularRefused",
    "UpgradeResult",
    "WebhookRefused",
    "__version__",
    "abstention_result",
    "authorize",
    "build_document",
    "build_event",
    "build_notebook",
    "check_document",
    "check_notebook",
    "check_profile_versions",
    "check_server_version",
    "diff_documents",
    "dump_document",
    "dump_notebook",
    "export_ro_crate",
    "handoff_hgvs",
    "operations",
    "poll_until",
    "prepare_mme_export",
    "problem",
    "refusal_problem",
    "render_lock",
    "render_tables",
    "requires_session",
    "sign",
    "upgrade_v1",
    "validate_import_locally",
    "verify",
]
