"""12b R2 lanes (SB10-13): curated safety-panel rows and the BindingDB and Pharos link-outs.

The safety panel is a curated, versioned and reviewed list of off-target proteins (SB10 section 4, decision SB10-D6: none at R1, a reviewed list at R2). A panel
protein that has no measured row in the sources gets one typed row, `NOT_MEASURED_IN_SOURCES`, with no value, no document and no gap: it states that nothing
was found, never that nothing exists. The panel is read from a supplied list; the list that ships with the tests is synthetic. The sign-off (OD-056) is unset
by default, so panel rows carry the label DEFAULT_ASSUMED with the decision id and are unreviewed.

BindingDB and Pharos are link-out only (SB10 section 4, "after endpoint and terms are read", LICENCE flag): this package holds no URL for either, reads neither
and stores no value from either. Their register class letters come from `genoarch_resources` through `licence.effective_class`.
"""

from typing import Any, Dict, List, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

from . import licence, registry, vocab

LINK_OUT_SOURCES = ("bindingdb", "pharos")  # SB10 section 4 (R2 lanes); the register ids are in `licence.REGISTER_IDS`
_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,127}$"


class _Shim(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)


class PanelEntry(_Shim):
    """One protein of the panel: its UniProt accession and symbol."""

    uniprot: str = Field(pattern=_ID)
    symbol: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")


class SafetyPanel(_Shim):
    """A versioned panel list. `reviewed_by` stays None until the owner signs it off (OD-056)."""

    version: str = Field(pattern=_ID)
    reviewed_by: str = ""
    entries: List[PanelEntry]


def panel_row(entry: PanelEntry) -> Dict[str, Any]:
    """The typed row of one panel protein that has no measured value: no `by_type`, no evidence, no gap (the guard checks this)."""
    return {
        "uniprot": entry.uniprot,
        "symbol": entry.symbol,
        "chembl_targets": [],
        "status": vocab.SAFETY_PANEL_STATUS,
        "by_type": [],
        "paired_gaps": [],
        "flags": ["safety_panel_row"],
        "evidence": [],
    }


def apply_panel(compound_entry: Dict[str, Any], panel: SafetyPanel, targets: Mapping[str, Any] = ()) -> Dict[str, Any]:
    """A copy of a 12b compound entry with one panel row for every panel protein that the entry does not already hold or index; targets stay sorted
    by symbol."""
    held = {t["uniprot"] for t in compound_entry["targets"]} | {compound_entry["index_target"]["uniprot"]}
    added = [panel_row(e) for e in panel.entries if e.uniprot not in held]
    merged = sorted(compound_entry["targets"] + added, key=lambda t: (t["symbol"], t["uniprot"]))
    return {**compound_entry, "targets": merged, "abstentions": [] if merged else compound_entry["abstentions"]}


def link_out_rows(register: Any) -> List[Dict[str, Any]]:
    """One row per link-out source: the register class letter and the fixed sentence. No URL is held and nothing is read from either source."""
    return [
        {
            "source": source,
            "state": "LINK_OUT_ONLY",
            "licence_class": licence.effective_class(register, source),
            "message": registry.TEMPLATES["panel.link_out"],
            "url": None,
        }
        for source in LINK_OUT_SOURCES
    ]


def synthetic_panel() -> SafetyPanel:
    """A synthetic two-protein panel for tests and the worked example (invented accessions; not a real safety panel)."""
    return SafetyPanel(
        version="SYN-PANEL-1",
        reviewed_by="",
        entries=[PanelEntry(uniprot="SYN-UP-0007", symbol="PANEL_P"), PanelEntry(uniprot="SYN-UP-0008", symbol="PANEL_Q")],
    )


def entries_of(panel: SafetyPanel) -> Sequence[str]:
    """The accessions of a panel, sorted (used by tests and the report)."""
    return sorted(e.uniprot for e in panel.entries)
