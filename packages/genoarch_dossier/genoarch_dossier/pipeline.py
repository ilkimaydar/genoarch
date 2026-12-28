"""The pipeline: parsed input to guarded dossier to rendered text. Nothing is rendered unless every guard passes, and every output text is scanned again."""

from __future__ import annotations

import json
from typing import Any

from . import numbers, pii, wording
from .assemble import assemble
from .canonical import pretty_json, sha256_hex
from .errors import InputError
from .model import Dossier, parse_input, to_plain
from .render_html import render_html as _html
from .render_md import render_markdown as _markdown

FORMATS = ("json", "md", "html")


def _no_constant(name: str) -> Any:
    raise InputError("V07", "", "the JSON holds NaN or an infinity, which is not a number")


def _no_duplicates(pairs: list) -> dict:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise InputError("V02", "", "an object repeats a field name")
    return dict(pairs)


def load_json(text: str) -> Any:
    """Parse JSON text, refusing NaN, infinities, repeated field names and anything that is not JSON."""
    try:
        return json.loads(text, parse_constant=_no_constant, object_pairs_hook=_no_duplicates)
    except json.JSONDecodeError:
        raise InputError("V01", "", "the input is not valid JSON") from None
    except RecursionError:
        raise InputError("V01", "", "the input is nested too deeply") from None


def build(raw: Any) -> Dossier:
    """Run the full pipeline on a parsed input: PII guard, validation, assembly, PII guard on the dossier, wording guard, numbers guard."""
    pii.check_input(raw)
    dossier = assemble(parse_input(raw), sha256_hex(raw))
    pii.check_dossier(dossier)
    wording.enforce(dossier)
    numbers.enforce(dossier, raw)
    return dossier


def render_json(dossier: Dossier) -> str:
    """The canonical JSON form of the dossier: sorted keys, two-space indent, LF, one final newline. Byte-stable."""
    text = pretty_json(to_plain(dossier))
    pii.check_rendered(text, "output:json")
    return text


def render_markdown(dossier: Dossier) -> str:
    """The Markdown form of the dossier, scanned for personal data before it is returned."""
    text = _markdown(dossier)
    pii.check_rendered(text, "output:md")
    return text


def render_html(dossier: Dossier) -> str:
    """The self-contained HTML form of the dossier, scanned for personal data before it is returned."""
    text = _html(dossier)
    pii.check_rendered(text, "output:html")
    return text


def render(dossier: Dossier, fmt: str) -> str:
    """Render in one of FORMATS ("json", "md", "html")."""
    renderers = {"json": render_json, "md": render_markdown, "html": render_html}
    if fmt not in renderers:
        raise ValueError(f"format must be one of {', '.join(FORMATS)}")
    return renderers[fmt](dossier)
