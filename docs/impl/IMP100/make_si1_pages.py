"""Builds the SI1 screen pages of IMP100: web/si1_<screen>.html and web/js/si1_<screen>_data.js, from files that are in this repository.

Inputs (read, never written):
  web/data/si1_<screen>.synthetic.json                 the screen: sections and blocks, every string with a source (SYNTHETIC, not a real person)
  docs/impl/IMP35/SI1_message_register.snapshot.tsv    a byte copy of the SI1 message register (174 rows); the register text is copied word for word
Outputs: web/si1_<screen>.html (the shell) and web/js/si1_<screen>_data.js (the data and the register rows it uses, embedded so that the page makes no request).
Run `python docs/impl/IMP100/make_si1_pages.py` to rewrite them. A test compares the committed files with this script's output, so a hand edit fails.

A message may be used on a screen only when its register row has exact text and the IMP35 rule does not hold it: HELD (the register or the spec says the text is
untrue or unsettled for some trigger, owner row OWN05-230) and CHANGED (Step 1 wording the live page no longer uses, owner row OWN05-231) rows are refused here.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REGISTER = ROOT / "docs" / "impl" / "IMP35" / "SI1_message_register.snapshot.tsv"
NO_TEXT = "[NO EXACT TEXT IN SPEC]"
HELD = {"SI1-M003", "SI1-M031", "SI1-M085", "SI1-M041", "SI1-M134", "SI1-M138", "SI1-M153", "SI1-M157", "SI1-M163"}
CHANGED = {"SI1-M004", "SI1-M005", "SI1-M007", "SI1-M008"}
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'"
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath d='M7 28V15a9 9 0 0 1 18 0v13' "
           "fill='none' stroke='%2314171a' stroke-width='3'/%3E%3C/svg%3E")
RUO_LINE = "Research use only. Not a medical device. Not for diagnosis."
PREVIEW_FOOTER = "Preview. Connected to nothing."
NOSCRIPT = ("This page needs JavaScript: its content is read from data embedded in the page. It makes no network request. Research use only.")

# One entry per screen: the page title is a screen name of the SI1 spec section 2 (information architecture table).
SCREENS = {
    "gate": {"title": "Sign-in, terms and case limits (preview) - Genoarch", "sc": ["SC02", "SC03", "SC04"], "tasks": ["SI1-T03"]},
    "evidence": {"title": "Evidence drawer and method card (preview) - Genoarch", "sc": ["SC12", "SC13"], "tasks": ["SI1-T09"]},
    "asof": {"title": "As-of control (preview) - Genoarch", "sc": ["SC09"], "tasks": ["SI1-T08"]},
    "runs": {"title": "Runs, replay and compare (preview) - Genoarch", "sc": ["SC14"], "tasks": ["SI1-T11"]},
    "plan": {"title": "Plan preview and run monitor (preview) - Genoarch", "sc": ["SC09", "SC10"], "tasks": ["SI1-T07"]},
    "review": {"title": "Review and sign-off (preview) - Genoarch", "sc": ["SC15"], "tasks": ["SI1-T12"]},
    "export": {"title": "Export and release confirmation (preview) - Genoarch", "sc": ["SC17", "SC18"], "tasks": ["SI1-T10"]},
    "account": {"title": "Account (preview) - Genoarch", "sc": ["SC19"], "tasks": ["SI1-T13"]},
}


def register_rows() -> dict[str, dict]:
    rows = list(csv.reader(REGISTER.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    head, body = rows[0], rows[1:]
    assert head[:6] == ["id", "source spec and section", "code", "exact text", "trigger", "step or layer"], head
    return {r[0]: {"id": r[0], "code": r[2], "text": r[3], "status": "SPECIFIED", "spec": r[1], "step": r[5]} for r in body}


def message_ids(node) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        if isinstance(node.get("message"), str):
            found.append(node["message"])
        for v in node.values():
            found += message_ids(v)
    elif isinstance(node, list):
        for v in node:
            found += message_ids(v)
    return found


def build_data(screen: str, rows: dict[str, dict] | None = None) -> dict:
    rows = rows if rows is not None else register_rows()
    src = json.loads((ROOT / "web" / "data" / f"si1_{screen}.synthetic.json").read_text(encoding="utf-8"))
    ids = sorted(set(message_ids(src["sections"])) | set(src.get("messages_used", [])))
    for mid in ids:
        if mid not in rows:
            raise SystemExit(f"{screen}: message {mid} is not in the register")
        if rows[mid]["text"] == NO_TEXT or rows[mid]["text"].strip() == "":
            raise SystemExit(f"{screen}: message {mid} has no exact text in the register")
        if mid in HELD or mid in CHANGED:
            raise SystemExit(f"{screen}: message {mid} is held or changed (owner rows OWN05-230, OWN05-231) and may not be used on a screen")
    data = dict(src)
    data["messages"] = [rows[m] for m in ids]
    return data


def data_js(screen: str, data: dict) -> str:
    body = json.dumps(data, ensure_ascii=True, indent=2).replace("</", "<\\/")
    return (
        f"/* Generated by docs/impl/IMP100/make_si1_pages.py from web/data/si1_{screen}.synthetic.json\n"
        " * and the SI1 message register snapshot. Do not edit by hand.\n"
        f" * SYNTHETIC, not a real person. Research use only. */\n"
        "(function (root) {\n  \"use strict\";\n  root.GenoarchSi1Data = root.GenoarchSi1Data || {};\n"
        f"  root.GenoarchSi1Data[\"{screen}\"] = {body};\n"
        "})(typeof globalThis !== \"undefined\" ? globalThis : this);\n"
    )


def page_html(screen: str, data: dict) -> str:
    meta = SCREENS[screen]
    title = meta["title"]
    name = data["page"]["title"]["text"].lower()
    desc = f"Preview of the {name} screen of the SI1 design, for a synthetic case. Nothing here calls a server. Research use only."
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="color-scheme" content="light">
<link rel="icon" type="image/svg+xml" href="{FAVICON}">
<link rel="stylesheet" href="css/app.css">
<link rel="stylesheet" href="css/si1_screens.css">
</head>
<body class="s1-page" data-screen="{screen}">
<a class="skip" href="#s1-main">Skip to content</a>
<header class="masthead">
  <div class="masthead-inner">
    <a class="brand" href="index.html">Genoarch</a>
    <nav class="nav" aria-label="Main">
      <a href="index.html#analyze">Analyze</a>
      <a href="index.html#method">Method</a>
      <a href="index.html#literature">Literature</a>
      <a href="roadmap.html">Roadmap</a>
      <a href="models.html">Models and services</a>
      <a href="board.html">Case board</a>
      <a href="index.html#about">About</a>
      <a href="index.html#legal">Legal</a>
    </nav>
  </div>
</header>

<main id="s1-main" tabindex="-1">
  <noscript><p class="s1-status">{NOSCRIPT}</p></noscript>
  <div id="s1-body"></div>
</main>

<div id="s1-live" class="sr-only" role="status" aria-live="polite" aria-atomic="true"></div>

<footer class="footer">
  <div class="inner">
    <p class="ruo-footer">{RUO_LINE}</p>
    <p class="meta">{PREVIEW_FOOTER}</p>
  </div>
</footer>
<script src="js/si1_{screen}_data.js"></script>
<script src="js/si1_core.js"></script>
<script src="js/si1_{screen}.js"></script>
</body>
</html>
"""


def screens_present() -> list[str]:
    return [s for s in SCREENS if (ROOT / "web" / "data" / f"si1_{s}.synthetic.json").is_file()]


def build_all(rows: dict[str, dict] | None = None) -> dict[str, str]:
    """Relative path -> text of every generated file."""
    rows = rows if rows is not None else register_rows()
    out: dict[str, str] = {}
    for screen in screens_present():
        data = build_data(screen, rows)
        out[f"web/si1_{screen}.html"] = page_html(screen, data)
        out[f"web/js/si1_{screen}_data.js"] = data_js(screen, data)
    return out


def register_digest() -> str:
    return hashlib.sha256(REGISTER.read_bytes()).hexdigest()


def main(dest: Path | None = None) -> list[str]:
    base = Path(dest) if dest else ROOT
    written = []
    for rel, text in build_all().items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(rel)
    return written


if __name__ == "__main__":
    print("\n".join(main()))
    print("register sha256", register_digest(), file=sys.stderr)
