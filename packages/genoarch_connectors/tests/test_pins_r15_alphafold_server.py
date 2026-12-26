"""R15 pins for the three fixed texts that the AlphaFold Server preparer hands to a researcher (rows PIN15-connectors-023, -027 and -028).

`STEPS_FOR_RESEARCHER`, `TERMS_BANNER` and `EGRESS_NOTICE` tell a person what the platform does not do: it does not read the provider's terms, does not
submit, and does not keep results. The module docstring (which cites decision A13-D1) states that stance; no source states the wording. The tests therefore
pin the current wording, sentence by sentence, through the record that `prepare` returns: a change of wording is an owner decision, not a bug. The fourth step
names OD-022 (default: not accepted) and the banner calls results class D; OD-022 is the open owner row OWN05-114 (accept user-supplied AlphaFold Server
outputs at all; default taken: refuse), so an owner answer to that row lists this test as one to edit together with the source text. The old suite checks only a
few words of these texts (UNVERIFIED, yourself, Google, one step). The sequence is a plainly fake one built here; no call is made.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from genoarch_connectors import AlphaFoldServerPreparer, NonCommercialAttestation
from genoarch_connectors.adapters import alphafold_server

NOW = "2026-12-23T12:00:00Z"

STEPS = (
    "Open the link in your browser and sign in with your own account.",
    "Read and accept the provider's terms yourself. The platform cannot do this for you.",
    "Paste each block below into the matching field of the web form, check the sequence and codes, and submit the job yourself.",
    "Keep the results to yourself. Do not upload them back unless the owner has enabled that (OD-022 default: not accepted).",
)
BANNER_SENTENCES = (
    "AlphaFold Server is a non-commercial service.",
    "This platform has not read its terms (UNVERIFIED) and does not run jobs, hold a login, queue work for other people or keep results.",
    "You sign in with your own account, accept the provider's terms yourself and submit the job yourself.",
    "The sequence below leaves your control for the provider when you submit it.",
    "Results are class D: use them only for yourself, do not share them with commercial organisations, and do not pass them to docking or screening.",
)
EGRESS = "Submitting sends the sequence to Google. You make that submission, not the platform (A13 section C, item 5)."


@dataclass(frozen=True)
class Source:
    """A minimal sequence source: anything with an accession and a sequence (a plainly fake 55-residue protein here)."""

    accession: str
    sequence: str


@pytest.fixture
def handoff():
    attestation = NonCommercialAttestation(
        statement_id="stmt-2026-0001", user_ref="user-7f3a", attested_at=NOW, non_commercial=True, organisation_is_commercial=False,
    )
    return AlphaFoldServerPreparer().prepare(source=Source("P35555", "A" * 55), attestation=attestation, prepared_at=NOW)


def test_the_four_steps_for_the_researcher_are_the_current_wording(handoff):
    """Sign in with your own account, accept the terms yourself, paste and submit yourself, keep the results; each step is compared whole."""
    assert alphafold_server.STEPS_FOR_RESEARCHER == STEPS
    assert handoff.steps_for_researcher == STEPS


def test_the_terms_banner_is_the_current_wording_sentence_by_sentence(handoff):
    """The banner says: non-commercial service, terms unread (UNVERIFIED), no jobs, login, queue or kept results, the person submits, results are class D."""
    assert alphafold_server.TERMS_BANNER == " ".join(BANNER_SENTENCES)
    for sentence in BANNER_SENTENCES:
        assert sentence in handoff.terms_banner
    assert handoff.terms_banner == " ".join(BANNER_SENTENCES)


def test_the_egress_notice_is_the_current_wording(handoff):
    """The notice says that submitting sends the sequence to the provider and that the person, not the platform, makes the submission."""
    assert alphafold_server.EGRESS_NOTICE == EGRESS
    assert handoff.egress_notice == EGRESS
