"""Notebook export (SF4 task 15, section 4.4, G03-033): a `.ipynb` that re-reads a run through the SDK, with a lock file and no genotypes by default.

Built with the standard library as nbformat 4.5 JSON (the nbformat package is not installed here, so the result was never opened by nbformat: UNVERIFIED; the
module checks format numbers, unique cell ids and empty outputs itself). The rules of the spec: no raw genotypes unless the user chooses
(`include_genotypes`, which adds a level-2 cell that needs an attestation id the user fills in); no hosted notebooks; a public notebook service must never
see case data (Binder is public) and the platform that bars third-party access to a user's files is a copy-your-own-file case only (L02B-059), so the first cell
says so; no outputs and no execution counts are stored; cell ids are derived from the run id, so the same input gives the same bytes.

The lock text is `name==version` lines from pins the caller passes. Package hashes are not included (UNVERIFIED: none was computed here).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ._version import __version__
from .common import RUO_NOTICE_EXT, digest
from .settings import DEFAULT_SETTINGS, Settings

NBFORMAT, NBFORMAT_MINOR = 4, 5
PROFILE = "notebook/out/1"
_RUN_ID = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_PIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_PIN_VERSION = re.compile(r"[0-9][A-Za-z0-9.+!_-]{0,31}")
_CELL_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
NO_PUBLIC_HOST = (
    "Do not open this file in a public hosted notebook service with case data, "
    "and use only your own copy where a platform bars third-party access to your files."
)


class NotebookError(ValueError):
    """A notebook that cannot be built; `code` is stable and the message holds no input."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class NotebookExport:
    """SF4's `ExportResult` for the `notebook` target; `lock_text` is the pinned requirements file that goes beside the notebook."""

    artefact: dict[str, Any]
    sidecar: dict[str, Any]
    loss_manifest: list[dict[str, str]]
    ruo_notice: str
    content_sha256: str
    lock_text: str

    def to_dict(self) -> dict[str, Any]:
        """The five SF4 parts as one JSON-like dict."""
        return {
            "artefact": self.artefact,
            "sidecar": self.sidecar,
            "loss_manifest": self.loss_manifest,
            "ruo_notice": self.ruo_notice,
            "content_sha256": self.content_sha256,
        }


def render_lock(pins: Mapping[str, str]) -> str:
    """Pinned requirement lines, sorted, one per package. Raises `NotebookError("E_LOCK_PIN")` for a name or version that is not plain."""
    lines = []
    for name, version in sorted(pins.items()):
        if not (isinstance(name, str) and isinstance(version, str) and _PIN_NAME.fullmatch(name) and _PIN_VERSION.fullmatch(version)):
            raise NotebookError("E_LOCK_PIN")
        lines.append(f"{name}=={version}")
    return "\n".join(lines) + "\n"


def _cell_id(run_id: str, index: int) -> str:
    return digest({"notebook": run_id, "cell": index})[:12]


def _cell(kind: str, run_id: str, index: int, source: str) -> dict[str, Any]:
    cell: dict[str, Any] = {"cell_type": kind, "id": _cell_id(run_id, index), "metadata": {}, "source": source.splitlines(keepends=True)}
    if kind == "code":
        cell.update({"execution_count": None, "outputs": []})
    return cell


def build_notebook(run_id: str, pins: Mapping[str, str], *, include_genotypes: bool = False, settings: Settings = DEFAULT_SETTINGS) -> NotebookExport:
    """The notebook for one run. `pins` are the lock entries (the package's own version is added when absent). Raises `NotebookError`."""
    if not (isinstance(run_id, str) and _RUN_ID.fullmatch(run_id)):
        raise NotebookError("E_RUN_ID")
    lock_pins = {"genoarch-interop-ext": __version__, **dict(pins)}
    lock = render_lock(lock_pins)
    texts = [
        (
            "markdown",
            f"# Re-read of run {run_id}\n\n{RUO_NOTICE_EXT}\n\n{NO_PUBLIC_HOST}\n\n"
            f"This notebook holds no outputs and no case data. Install the pinned packages first (`pip install -r requirements.lock`).",
        ),
        (
            "code",
            "import os\n\nfrom genoarch_interop_ext.sdk import Client\n\n"
            "client = Client(credential=os.environ.get('GENOARCH_CREDENTIAL'), credential_kind='api_key')"
            "  # set the variable yourself; nothing is stored in this file\n"
            f"RUN_ID = {run_id!r}",
        ),
        ("code", "summary = client.get_export(RUN_ID, 'tsv', level=1)\nprint(summary.body['content_sha256'])\nprint(summary.body['loss_manifest'])"),
    ]
    if include_genotypes:
        texts.append(
            (
                "markdown",
                "## Level 2 (genotypes)\n\n"
                "You chose to include genotype content. It needs a live attestation: fill in the id below. Do not share this notebook after running this cell.",
            )
        )
        texts.append(
            ("code", "ATTESTATION_ID = ''  # fill in; leave empty to refuse\nlevel2 = client.get_export(RUN_ID, 'tsv', level=2, attestation_id=ATTESTATION_ID)")
        )
    cells = [_cell(kind, run_id, i, text) for i, (kind, text) in enumerate(texts)]
    notebook = {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
            "udp": {"profile": PROFILE, "includes_genotypes": include_genotypes, "lock_sha256": digest(lock)},
        },
        "nbformat": NBFORMAT,
        "nbformat_minor": NBFORMAT_MINOR,
    }
    manifest: list[dict[str, str]] = [{"field": "outputs", "reason": "never_stored"}, {"field": "package_hashes", "reason": "not_computed_unverified"}]
    if not include_genotypes:
        manifest.insert(0, {"field": "genotypes", "reason": "default_no_genotypes"})
    sidecar = {
        "profile": PROFILE,
        "run_id": run_id,
        "includes_genotypes": include_genotypes,
        "lock_sha256": digest(lock),
        "pins": dict(sorted(lock_pins.items())),
        "ruo": True,
    }
    body = {"artefact": notebook, "sidecar": sidecar, "loss_manifest": manifest, "ruo_notice": RUO_NOTICE_EXT}
    return NotebookExport(notebook, sidecar, manifest, RUO_NOTICE_EXT, digest(body), lock)


def dump_notebook(notebook: Mapping[str, Any]) -> str:
    """The `.ipynb` text: sorted keys, one-space indent as Jupyter writes it, one final newline."""
    return json.dumps(notebook, sort_keys=True, indent=1, ensure_ascii=False) + "\n"


def check_notebook(notebook: Any, *, allow_genotypes: bool = False) -> list[str]:
    """Problems of a notebook (empty list is a pass): format numbers, unique valid cell ids, no outputs, no level-2 call unless allowed, the notice present."""
    if not isinstance(notebook, Mapping):
        return ["not a mapping"]
    problems: list[str] = []
    if notebook.get("nbformat") != NBFORMAT or notebook.get("nbformat_minor") != NBFORMAT_MINOR:
        problems.append("format numbers are not 4.5")
    cells = notebook.get("cells")
    if not isinstance(cells, list) or not cells:
        return problems + ["no cells"]
    ids = [c.get("id") for c in cells if isinstance(c, Mapping)]
    if len(ids) != len(cells) or len(set(ids)) != len(ids) or not all(isinstance(i, str) and _CELL_ID.fullmatch(i) for i in ids):
        problems.append("cell ids are missing, repeated or invalid")
    text = ""
    for cell in cells:
        text += "".join(cell.get("source", []))
        if cell.get("cell_type") == "code" and (cell.get("outputs") or cell.get("execution_count") is not None):
            problems.append("a code cell holds outputs or an execution count")
    if not allow_genotypes and "level=2" in text:
        problems.append("a level-2 call without the genotype choice")
    if RUO_NOTICE_EXT not in text:
        problems.append("the research-use notice is missing")
    if re.search(r"(?<![0-9a-f])[0-9a-f]{40,}(?![0-9a-f])", text):
        problems.append("a long hex string in a cell")
    return problems


__all__ = [
    "NBFORMAT",
    "NBFORMAT_MINOR",
    "NO_PUBLIC_HOST",
    "NotebookError",
    "NotebookExport",
    "PROFILE",
    "build_notebook",
    "check_notebook",
    "dump_notebook",
    "render_lock",
]
