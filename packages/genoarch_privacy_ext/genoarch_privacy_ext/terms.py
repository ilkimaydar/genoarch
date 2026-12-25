"""The provider terms table of SF3 section 3 and 4.6 (task F3-10).

SF3 section 3 lists what four provider-term readings said about personal data. They are quoted from the specification's own table, which took them from L02B
and did not re-fetch them (L02B-060, 063, 065, 067; Hugging Face rows 054 to 058: no PHI clause found). Nothing here was read from a provider's page, so
every entry is `UNVERIFIED`, and an absence of a bar is not permission (SF3 row: "no PHI clause found" says only that none was found).

The table decides one thing: whether a destination service may receive a payload that was derived from a case. A service that is not in the table is
refused (SF3 section 7: "provider absent from the terms table: no score or refusal"). A service marked as barring personal data is refused for payloads
derived from a case unless an agreement is recorded as on file by the caller.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Mapping, Optional

from ._common import UNVERIFIED


@dataclass(frozen=True)
class ProviderTerms:
    service: str  # a ServiceName token, as in the F1 `processors_allowed` list
    kind: str  # public_data | storage | model | platform
    bars_personal_data: bool
    needs: Optional[str]  # what the reading says would lift the bar (SF3 section 3 wording), or None
    source_row: str  # the L02B row quoted by SF3, or the SF3 section
    status: str = UNVERIFIED


# Service tokens are this package's own labels for the providers SF3 section 3 names; the F1 `processors_allowed` list is the place the project fixes them.
_ROWS: Final = (
    ProviderTerms("gemini_unpaid", "model", True, None, "L02B-060", UNVERIFIED),
    ProviderTerms("supabase", "storage", True, "a business associate agreement", "L02B-063", UNVERIFIED),
    ProviderTerms("cloudflare_pages", "platform", True, "written consent", "L02B-065", UNVERIFIED),
    ProviderTerms("zenodo", "storage", True, "anonymised or consented data", "L02B-067", UNVERIFIED),
    ProviderTerms("huggingface_hub", "platform", False, None, "L02B-054 to 058 (no PHI clause found)", UNVERIFIED),
    ProviderTerms("platform_worker", "platform", False, None, "SF3 section 2 worked example: the platform's own worker", UNVERIFIED),
)
DEFAULT_TERMS: Final[Mapping[str, ProviderTerms]] = {row.service: row for row in _ROWS}
# Services that carry no case content by construction: the E1 public-data lookups (region or gene symbol only). Not part of the L02B readings.
PUBLIC_DATA_PREFIXES: Final = ("gnomad", "clinvar", "ensembl_rest")


def terms_for(service: Optional[str], table: Mapping[str, ProviderTerms] = DEFAULT_TERMS) -> Optional[ProviderTerms]:
    """The entry for a service, or None when the table does not list it. A public-data lookup service has an implicit entry that bars nothing."""
    if service is None:
        return None
    if service in table:
        return table[service]
    if any(service == p or service.startswith(p + "_") for p in PUBLIC_DATA_PREFIXES):
        return ProviderTerms(service, "public_data", False, None, "SF3 section 4.6: E1 and E2 name public lookups", UNVERIFIED)
    return None
