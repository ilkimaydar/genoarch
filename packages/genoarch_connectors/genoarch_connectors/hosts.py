"""Constants shared by the transports and the adapter policies.

The pacing table is the single source of per-host minimum gaps; every adapter policy repeats its host's value and a
test keeps the two in step. Gaps are floors for one process. A platform-wide limiter (A10 task 12, SF6 F6-04) sits above.
"""

from __future__ import annotations

USER_AGENT = "genoarch-research/0.1"
"""Generic client name. No contact address, no mailto, no account (identifier hygiene, decisions D-115 and D-125)."""

NCBI_TOOL = "udp-research"
"""Value of the NCBI `tool` parameter, as compliance rows CE-023 and CE-065 require (`tool=udp-research`, no email address).

The User-Agent above is the brief's `genoarch-research/0.1`. The two names differ on purpose; the owner may align them."""

ENV_ALLOW_NETWORK = "GENOARCH_ALLOW_NETWORK"

# Host -> minimum seconds between two request starts. Sources in each adapter policy.
HOST_INTERVALS_S: dict[str, float] = {
    "www.ebi.ac.uk": 1.0,  # Europe PMC self-limit 1 request/s (CE-064); the ChEMBL REST path shares this host
    "eutils.ncbi.nlm.nih.gov": 0.5,  # at most 3/s (L02A-51, CE-065); 0.5 s matches the project's lit_helpers pacing
    "rest.ensembl.org": 0.2,  # header-advertised, historically about 15/s (A4 section 2.2); 0.2 s is this package's pick
    "rest.uniprot.org": 0.5,  # no limit published (L02A-26); 0.5 s is this package's pick
    "api.platform.opentargets.org": 0.5,  # no limit documented (L02A-32); 0.5 s spacing per CE-055
    "api.monarchinitiative.org": 0.2,  # not published; A4 says be polite, at most 5 requests/s
}

DEFAULT_INTERVAL_S = 1.0
"""Gap for a host that is in no policy. LiveTransport also refuses hosts outside its allow-list."""
