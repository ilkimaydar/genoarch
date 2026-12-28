"""Genoarch research findings dossier generator (Step 17 renderer). Research use only; asserts no diagnosis and gives no clinical advice.

`build(raw_input)` validates and guards an input and returns a `Dossier`; `render_json`, `render_markdown` and `render_html` turn it into files.
"""

from .assemble import assemble_raw, content_hash, verify_content_hash
from .constants import GENERATOR_VERSION as __version__
from .errors import DossierError, InputError, NumbersFailure, PiiRefusal, WordingFailure
from .model import Dossier, DossierInput, parse_input, to_plain
from .pipeline import FORMATS, build, load_json, render, render_html, render_json, render_markdown

__all__ = [
    "Dossier",
    "DossierError",
    "DossierInput",
    "FORMATS",
    "InputError",
    "NumbersFailure",
    "PiiRefusal",
    "WordingFailure",
    "__version__",
    "assemble_raw",
    "build",
    "content_hash",
    "load_json",
    "parse_input",
    "render",
    "render_html",
    "render_json",
    "render_markdown",
    "to_plain",
    "verify_content_hash",
]
