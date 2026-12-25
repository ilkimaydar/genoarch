"""The choices that the specs leave to the owner, in one place. Every output built under one of them is labelled DEFAULT_ASSUMED.

Each default is the recommendation of the interface decisions (IFC04_themes.tsv) or the wording of the work brief; nothing here is decided by
the owner yet. One test per field shows that another value changes the output.
"""

from __future__ import annotations

from dataclasses import dataclass

# label -> where the default comes from (decision or theme id, then the contract-table row)
DEFAULT_ASSUMED_LABELS: dict[str, str] = {
    "moi_when_several": "TH06 option (a); IFC03-L003",
    "stub_status": "TH30 option (a) and the IMP52 brief; IFC03-L094 and AM17 say SKIPPED",
    "no_modality_fit_status": "IFC03-L064 (owner decision pending)",
    "s05_withheld": "IFC03-L007 (owner decision pending)",
    "partial_panels": "TH14 option (a); IFC03-L098",
    "target_id_separator": "IFC03-L044 (rule is a proposal; AM16)",
}


@dataclass(frozen=True)
class Settings:
    """DEFAULT_ASSUMED choices. Frozen: build a new object to change one."""

    # S05 to S09: several modes of inheritance for one gene. "unknown" passes the S09 word `unknown`; "refuse" raises HO_MOI_AMBIGUOUS.
    moi_when_several: str = "unknown"
    # S12 and S13 stub envelopes: ABSTAINED (the brief's wording) or SKIPPED (IFC03 line 94, AM17).
    stub_status: str = "ABSTAINED"
    # S09 decision no_modality_fit as an S15 envelope status: SUCCEEDED (with a flag in the payload) or ABSTAINED.
    no_modality_fit_status: str = "SUCCEEDED"
    # S05 gate withheld its answer: "pass_with_note" converts and records the gate state, "refuse" raises HO_S05_WITHHELD.
    s05_withheld: str = "pass_with_note"
    # An S09, S10 or S11 object that holds both panels and an abstention: "payload_flag" keeps the panels inside the payload beside a stage flag
    # (TH14 option a); "sidecar" returns the abstention as the stage result and the panels beside it (the IFC03-A14 sketch).
    partial_panels: str = "payload_flag"
    # Joins gene and disease into the S18 target id. The A07 sketch used a bar, which the S18 identifier pattern refuses.
    target_id_separator: str = "__"

    def __post_init__(self) -> None:
        choices = {
            "moi_when_several": ("unknown", "refuse"),
            "stub_status": ("ABSTAINED", "SKIPPED"),
            "no_modality_fit_status": ("SUCCEEDED", "ABSTAINED"),
            "s05_withheld": ("pass_with_note", "refuse"),
            "partial_panels": ("payload_flag", "sidecar"),
        }
        for name, allowed in choices.items():
            if getattr(self, name) not in allowed:
                raise ValueError(f"{name} must be one of {allowed}")
        if not self.target_id_separator or any(ch not in "_.:-" for ch in self.target_id_separator):
            raise ValueError("target_id_separator must be made of _ . : - only (the S18 identifier pattern)")

    def labels(self, *names: str) -> list[str]:
        """DEFAULT_ASSUMED labels for the named choices, as `DEFAULT_ASSUMED:<name>=<value> (<decision id>)`."""
        return [f"DEFAULT_ASSUMED:{name}={getattr(self, name)} ({DEFAULT_ASSUMED_LABELS[name]})" for name in names]
