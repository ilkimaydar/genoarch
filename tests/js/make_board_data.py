"""Builds web/js/board_data.js, the data of the case board preview (IMP35, spec SI1), from files that are in this repository.

Inputs (all read, none written):
  docs/impl/IMP35/SI1_message_register.snapshot.tsv   a byte copy of the SI1 message register (174 rows); its digest is printed in the data
  web/data/roadmap.json                               step names, roadmap status and release of every step
  web/js/app.js                                       the live Step 1 page, searched for the register's Step 1 messages
Output: web/js/board_data.js (one embedded script, so the page needs no request).

Everything on the page comes from three places: the register (message text, word for word), the roadmap data (step names and status) and the strings
in this file, each with a source label. All case data is SYNTHETIC. Run `python tests/js/make_board_data.py` to rewrite the file; a test compares the
committed file with this script's output, so a hand edit fails.

The status of a message ("true today") is decided here by rule, not by hand:
  NO_TEXT    the register has no exact text for the row (the spec names a code and gives no sentence). The page shows no invented text.
  LIVE       a Step 1 message that is found word for word in web/js/app.js today.
  CHANGED    a Step 1 message whose register text is no longer found in web/js/app.js (the live page words it differently now).
  HELD       exact text, but the register's own note or a conflict recorded in the SI1 spec says the text is untrue or unsettled for some trigger.
  SPECIFIED  exact text in a spec; nothing connected to this page produces it.
"""
# ruff: noqa: E501  (the generator keeps one register-derived string or one data row per line, so that a line of the data matches a line of the spec)
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTER = ROOT / "docs" / "impl" / "IMP35" / "SI1_message_register.snapshot.tsv"
ROADMAP = ROOT / "web" / "data" / "roadmap.json"
APP_JS = ROOT / "web" / "js" / "app.js"
OUT_REL = Path("web") / "js" / "board_data.js"

NO_TEXT = "[NO EXACT TEXT IN SPEC]"
SRC_SPEC = "SI1 spec section 2 (information architecture and card anatomy)"
SRC_WIRE = "SI1_examples/case_board.synthetic.html (wireframe, synthetic)"
SRC_PAGE = "IMP35 page text, written for this preview"
SRC_ROAD = "web/data/roadmap.json"

# Rows whose text is untrue or unsettled for some trigger, with the reason in this project's own words. Ids and tags are the register's.
HELD = {
    "SI1-M003": "The live Step 1 page words its equivalent so that it does not read as an examination order (SCOPE02-006); this text still says 'Examining ...', so it is held until the owner decides.",
    "SI1-M031": "The register note says the phrase about a threshold is false when no hypothesis leads or the calibration is void; one template serves three reasons (K19).",
    "SI1-M085": "Same wording as SI1-M031, so the same problem (K19).",
    "SI1-M041": "The text says no docking or screening step was run, but another spec lets the ligand tier run after this stop (K17).",
    "SI1-M134": "The template always says credits were charged; the credit spec charges for work done and nothing for a platform-side cause (K9).",
    "SI1-M138": "The text says what the account holds, which is false when the platform's own GPU quota ends (K5).",
    "SI1-M153": "Whether an outage on the platform side is an abstention or a failure is disputed (K4); the row text also carries a fixed example time.",
    "SI1-M157": "Example row text with a fixed example p value; it is not a template.",
    "SI1-M163": "Example wording from a test, with invented numbers; it is not a template.",
}

# The register's notes are commentary, not message text. One note carries a phrase that a repository wording test (SCOPE02-006) bans from shipped files, so the
# displayed note is reworded with the project's own term for the same table. The message text itself is never edited.
NOTE_FIXES = {"names three phenotypes to examine next (L4)": "names three terms that would most change the ranking (L4)"}

STATUS_WORDS = [
    {"id": "LIVE", "label": "Live in the Step 1 page", "meaning": "Found word for word in web/js/app.js today."},
    {"id": "CHANGED", "label": "Changed in the Step 1 page", "meaning": "The register text is no longer found in web/js/app.js; the live page words it differently now. Not shown as current."},
    {"id": "SPECIFIED", "label": "Specified, not connected", "meaning": "Exact text in a spec. Nothing connected to this page produces it. It is shown as a specimen."},
    {"id": "HELD", "label": "Held: wording disputed", "meaning": "Exact text, but the register or the SI1 spec records that it is untrue or unsettled for some trigger. Not used on any card."},
    {"id": "NO_TEXT", "label": "No text in the spec", "meaning": "The spec names a code and gives no sentence. This page invents none."},
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_register() -> list[dict]:
    rows = list(csv.reader(REGISTER.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    head, body = rows[0], rows[1:]
    assert head == ["id", "source spec and section", "code", "exact text", "trigger", "step or layer", "audience", "plain-language note"], head
    app = APP_JS.read_text(encoding="utf-8")
    out = []
    for r in body:
        mid, source, code, text, trigger, step, audience, note = r
        gap = text.strip() == NO_TEXT
        names = list(dict.fromkeys(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", text)))
        tags = sorted(set(re.findall(r"\bK\d{1,2}\b", note)), key=lambda t: int(t[1:]))
        clean_note = re.sub(r"\s*Readability:[^\n]*$", "", note).strip()
        for bad, good in NOTE_FIXES.items():
            clean_note = clean_note.replace(bad, good)
        if gap:
            status, reason = "NO_TEXT", "The spec names the code and gives no sentence; nothing is invented here."
        elif source.startswith("repo web/js/app.js"):
            fragments = [f.strip() for f in re.split(r"\{[^{}]*\}", text) if len(f.strip()) >= 6]
            if fragments and all(f in app for f in fragments):
                status, reason = "LIVE", "Found word for word in web/js/app.js today."
            else:
                status, reason = "CHANGED", "The register text is no longer found in web/js/app.js; the live Step 1 page words this differently now."
        elif mid in HELD:
            status, reason = "HELD", HELD[mid]
        else:
            status, reason = "SPECIFIED", "Exact text in a spec; nothing connected to this page produces it."
        out.append({
            "id": mid, "spec": source, "code": code, "text": "" if gap else text, "trigger": trigger, "step": step, "audience": audience,
            "note": clean_note, "tags": tags, "placeholders": names, "status": status, "status_reason": reason,
        })
    return out


def read_roadmap() -> dict:
    return json.loads(ROADMAP.read_text(encoding="utf-8"))


def step_rows(road: dict) -> list[dict]:
    rows = []
    for r in road["rows"]:
        if r["kind"] != "Step":
            continue
        rows.append({"id": r["id"], "name": r["name"], "status": r["status"], "detail": r.get("status_detail", ""), "release": r["release"], "spec": r["spec"]})
    return rows


def roadmap_counts(road: dict) -> dict:
    counts: dict[str, int] = {}
    for r in road["rows"]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"rows": len(road["rows"]), "by_status": counts}


def S(text: str, source: str) -> dict:
    return {"text": text, "source": source}


def M(mid: str, values: dict | None = None, source: str = "register") -> dict:
    """A block whose text is the register message `mid`, with each {name} filled from `values` (SYNTHETIC values, never real ones)."""
    return {"message": mid, "values": values or {}, "source": source}


def card(cid: str, step: str, state: str, label: str, placement: str, parts: dict, steps: dict) -> dict:
    s = steps[step]
    where = (f"Placement in the full design: {placement}. Roadmap status of this step: {s['status']}"
             + (f" ({s['detail']})" if s["detail"] else "") + ". SYNTHETIC card: nothing ran here.")
    return {"id": cid, "step": step, "heading": f"Step {step}. {s['name']}", "state": state, "label": label, "where": S(where, SRC_ROAD + " row " + step + "; " + SRC_WIRE),
            "parts": parts}


def build_cards(steps: dict) -> list[dict]:
    off = "Not connected."
    cards = [
        card("C1", "1", "done", "Answered", "in this browser", {
            "verdict": [S("Top-ranked: Synthetic disorder A (SYN:D001). This is an invented example, not a ranking of any real case.", SRC_WIRE)],
            "confidence": [S("Model confidence 0.85 (SYNTHETIC figure). No reliability table is connected to this page, so no sentence about past cases is shown.", SRC_SPEC)],
            "evidence": [S("5 of 5 present terms matched (SYNTHETIC count).", SRC_WIRE)],
            "method": [S("Method and validation: " + off + " This preview reads no method card. The live Method page describes how Step 1 was evaluated.", SRC_SPEC)],
            "actions": [{"kind": "button", "label": "Re-run this step", "source": SRC_WIRE}, {"kind": "link", "label": "Open the live Method page", "href": "index.html#method", "source": SRC_PAGE}],
            "provenance": [S("Provenance ids: none. No run record is connected.", SRC_SPEC)],
        }, steps),
        card("C2", "3", "stale", "Out of date", "on the server (CPU)", {
            "banner": [S("A reference release changed after this ran. A newer release of a synthetic variant database is now current. The result below was computed on the "
                         "earlier release and is kept as it was. The change is not applied to this result until it is re-run.", SRC_WIRE)],
            "verdict": [S("12 variants passed the frequency and inheritance filters (SYNTHETIC count, computed on the earlier release).", SRC_WIRE)],
            "confidence": [S("None issued.", SRC_WIRE), M("SI1-M024", {"model": "the synthetic dominant-model filter"})],
            "actions": [{"kind": "button", "label": "Show what changed", "source": SRC_WIRE}, {"kind": "button", "label": "Re-run this step on current data", "source": SRC_WIRE}],
            "provenance": [S("Message id: SI1-M024 (the confidence line). No run record is connected.", SRC_SPEC)],
        }, steps),
        card("C3", "4", "abstained", "Declined to answer", "on the server (CPU)", {
            "banner": [M("SI1-M029", {"points_tier": "synthetic-tier", "points": "7", "lb": "0.80", "target": "0.90", "n": "300"})],
            "verdict": [S("No class was issued, and that is a result.", SRC_WIRE)],
            "not_mean": [M("SI1-M093")],
            "confidence": [S("None issued for a declined answer.", SRC_WIRE)],
            "would_change": [S("Not connected: the next-evidence recommender is not built. In the full design this part lists at most three kinds of evidence that could change the result.", SRC_SPEC)],
            "technical": [S("Register code CALIBRATION_GATE. The numbers in the sentence above are SYNTHETIC values filled into the register's template.", SRC_SPEC)],
            "provenance": [S("Message ids: SI1-M029, SI1-M093.", SRC_SPEC)],
        }, steps),
        card("C4", "5", "not_run", "Ready", "on the server (CPU)", {
            "verdict": [S("Why: Steps 1, 3 and 4 have finished (answered, out of date or declined), which is enough for this step to run in the full design.", SRC_WIRE)],
            "actions": [{"kind": "button", "label": "Run this step (open plan preview)", "source": SRC_WIRE}],
            "provenance": [S("Provenance ids: none. Nothing has run.", SRC_SPEC)],
        }, steps),
        card("C5", "7", "blocked", "Not allowed", "on the server (CPU)", {
            "banner": [M("SI1-M137")],
            "verdict": [S("Refused before it ran. Nothing was sent. Nothing was charged.", SRC_WIRE)],
            "technical": [S("Reason: licence (non-commercial terms). Typed resolution named in the register note: add_byok_key. Nothing here can add a key.", SRC_SPEC)],
            "actions": [{"kind": "link", "label": "Open Models and services (preview)", "href": "models.html", "source": SRC_PAGE}],
            "provenance": [S("Message id: SI1-M137.", SRC_SPEC)],
        }, steps),
        card("C6", "9", "failed", "Error", "on the server (CPU)", {
            "banner": [M("SI1-M136", {"stage": "Target assessment", "n": "3", "class_text": "infrastructure", "k": "4"})],
            "verdict": [S("This says nothing about the case. Other steps keep their results.", SRC_WIRE)],
            "actions": [{"kind": "button", "label": "Retry this step only", "source": SRC_WIRE}, {"kind": "button", "label": "Show the step log", "source": SRC_WIRE}],
            "provenance": [S("Message id: SI1-M136.", SRC_SPEC)],
        }, steps),
        card("C7", "10", "running", "Running", "on a GPU worker", {
            "verdict": [M("SI1-M154"), S("Synthetic: nothing is running. In the full design the elapsed time is shown here after 3 seconds, as text.", SRC_SPEC)],
            "actions": [{"kind": "button", "label": "Cancel this step", "source": SRC_WIRE}],
            "provenance": [S("Message id: SI1-M154.", SRC_SPEC)],
        }, steps),
        card("C8", "1", "superseded", "Replaced by a newer run", "in this browser", {
            "verdict": [S("Replaced by a newer SYNTHETIC run (SYN-RUN-0003). This view is read-only.", SRC_WIRE)],
            "actions": [{"kind": "button", "label": "Go to the run history", "source": SRC_WIRE}],
            "provenance": [S("Older synthetic run id: SYN-RUN-0001. No run record is connected.", SRC_SPEC)],
        }, steps),
    ]
    cards[7]["heading"] = cards[7]["heading"] + " (older run SYN-RUN-0001)"
    cards[7]["older"] = True
    return cards


def build() -> dict:
    road = read_roadmap()
    steps_list = step_rows(road)
    steps = {s["id"]: s for s in steps_list}
    messages = read_register()
    by_status: dict[str, int] = {}
    for m in messages:
        by_status[m["status"]] = by_status.get(m["status"], 0) + 1
    rc = roadmap_counts(road)
    states = [
        {"id": "not_run", "labels": ["Ready", "Waiting", "Not needed", "Not run", "Cancelled"], "from": "READY, PENDING, SKIPPED, BLOCKED, CANCELLED",
         "shows": "Why; Run this step when Ready.", "border": "dotted", "source": SRC_SPEC},
        {"id": "running", "labels": ["Running", "Cancelling"], "from": "RUNNING, CANCELLING", "shows": "Placement, a text wait, elapsed time after 3 seconds, Cancel.", "border": "solid, 2 px", "source": SRC_SPEC},
        {"id": "done", "labels": ["Answered"], "from": "SUCCEEDED", "shows": "Verdict, confidence, evidence.", "border": "solid, 1 px", "source": SRC_SPEC},
        {"id": "abstained", "labels": ["Declined to answer"], "from": "ABSTAINED", "shows": "Reason, what this does not mean, what would change it.", "border": "dashed", "source": SRC_SPEC},
        {"id": "blocked", "labels": ["Not allowed"], "from": "DENIED: consent, licence, terms, credits, scope, human needed", "shows": "What, who can fix it, actions; nothing run or charged.",
         "border": "double", "source": SRC_SPEC},
        {"id": "failed", "labels": ["Error"], "from": "FAILED", "shows": "Class, attempts, Retry this step only.", "border": "solid, 2 px", "source": SRC_SPEC},
        {"id": "stale", "labels": ["Out of date"], "from": "derived by the server", "shows": "What changed, since when; the old result is kept.", "border": "dashed", "source": SRC_SPEC},
        {"id": "superseded", "labels": ["Replaced by a newer run"], "from": "derived; the older run is opened", "shows": "Link to the newer run; read only.", "border": "solid, 1 px", "source": SRC_SPEC},
    ]
    not_connected = [
        ("Server and API (C09)", "No request is made after this page's own files load. The page has no address to call.", "SI1 section 2, API"),
        ("Sign-in, terms and case limits (SC02 to SC04)", "No account exists on this page. Accepting terms, attesting and confirming a release are separate human clicks in the full design; none can be done here.",
         "SI1 section 2, screen table"),
        ("Cases and intake (SC05 and SC06)", "No real case is loaded. The only case is the SYNTHETIC case SYN-0001. The separate intake preview page does not feed this board.", "SI1 section 2, screen table"),
        ("Steps (all of them)", "No step runs here. On the roadmap, " + ", ".join(f"{n} {k}" for k, n in sorted(rc['by_status'].items(), key=lambda kv: -kv[1])) + f" (of {rc['rows']} rows, steps, foundations and layers together).",
         SRC_ROAD),
        ("Run controls, plan preview and run monitor (SC08 to SC10)", "The run buttons are inactive and say so. Nothing can start, be cancelled or be retried.", "SI1 section 4.1"),
        ("Credits, price and ledger", "No credits exist and no price is shown. This page holds no balance.", "SI1 section 2, SC09 and SC19"),
        ("As-of control and reference releases (SC09)", "No resolver is connected, so no knowledge date can be chosen or checked.", "SI1 section 4.4"),
        ("Evidence drawer, method cards and provenance (SC12 and SC13)", "No run record, pin or ledger exists to open. A card shows the id of the register message it uses instead.", "SI1 section 4.2 and 4.3"),
        ("Run history, replay and diff (SC14)", "Not built. Planned for release R2 in the spec.", "SI1 section 2, screen table"),
        ("Review, sign-off, report, export and release (SC15 to SC18)", "Not connected. A report, a dossier or an export cannot be made here.", "SI1 section 2, screen table"),
        ("Storage, cookies and telemetry", "None. This page counts nothing, stores nothing and sends nothing.", "SI1 section 4.11, default"),
    ]
    data = {
        "schema": "genoarch-board",
        "schema_version": "1.0",
        "release": "R1 preview",
        "label": "SYNTHETIC. Case board preview built from SI1 and its message register. All case data is invented.",
        "register": {
            "file": "docs/impl/IMP35/SI1_message_register.snapshot.tsv", "source_digest": sha256_file(REGISTER), "rows": len(messages),
            "with_text": sum(1 for m in messages if m["status"] != "NO_TEXT"), "gaps": by_status.get("NO_TEXT", 0), "by_status": by_status,
        },
        "source_files": ["SI1 - Case board and front-end design.md", "SI1_message_register.tsv", "SI1_examples/case_board.synthetic.html", "web/data/roadmap.json", "web/js/app.js"],
        "page": {
            "title": S("Case board (preview)", SRC_SPEC),
            "ruo": S("Research use only. Not a medical device. Not for diagnosis.", "web/models.html footer wording; " + SRC_WIRE),
            "preview": S("PREVIEW for release R1. This page is connected to nothing: it calls no server, holds no account or credits, loads no real case and runs no step. "
                         "The case below is SYNTHETIC (SYN-0001): every name, count and figure in it is invented.", SRC_PAGE),
            "lede": S("One card per step. Each card says what the step found, how sure the tool is, and why it declined when it did. A declined step is a finished result, not an error.",
                      SRC_WIRE),
            "case": S("Case SYN-0001 (SYNTHETIC)", SRC_WIRE),
            "synthetic_values": S("Values filled into a register template on a card are SYNTHETIC. The words of the template are the register's, unchanged.", SRC_PAGE),
        },
        "not_connected": [{"item": i, "state": "Not connected", "detail": d, "source": s} for i, d, s in not_connected],
        "summary": [
            {"label": "Data class and limits", "text": "Not connected. The full design reads the governance record (data class, egress ceiling, attestation) from the server; this preview holds none.", "source": SRC_SPEC},
            {"label": "Knowledge as of", "text": "Not connected. No as-of control and no release dates are shown.", "source": SRC_SPEC},
            {"label": "Run policy", "text": "Not connected. No error budget, excluded resources or licence profile is set.", "source": SRC_SPEC},
            {"label": "Credits", "text": "Not connected. No account, no credits, no price.", "source": SRC_SPEC},
            {"label": "Gate", "text": "Not connected. No sign-in, no terms version and no case limits are checked.", "source": SRC_SPEC},
        ],
        "run_controls": {
            "hint": S("In the full design, Run all opens the plan preview with costs, licences and the as-of mode, and nothing starts until the person confirms there. Here the buttons are inactive.", SRC_SPEC),
            "buttons": [{"id": "run-all", "label": "Run all (open plan preview)"}, {"id": "run-selected", "label": "Run selected steps"}],
            "announce": "Nothing started. This board is not connected, so no step can run here. Nothing was sent or charged.",
        },
        "states": states,
        "state_note": "Every state has a text label. The border style is a second cue and the colour a third; colour never stands alone.",
        "steps": steps_list,
        "cards": build_cards(steps),
        "part_order": ["where", "banner", "verdict", "not_mean", "confidence", "evidence", "would_change", "method", "actions", "technical", "provenance"],
        "part_labels": {"where": "Where", "banner": "What happened", "verdict": "Verdict", "not_mean": "What this does not mean", "confidence": "Confidence",
                        "evidence": "Evidence", "would_change": "What would change it", "method": "Method and validation", "actions": "Actions", "technical": "Technical wording",
                        "provenance": "Provenance ids"},
        "statuses": STATUS_WORDS,
        "messages": messages,
        "glyph_rule": {"from": "\u2197", "to": "link", "source": "register note of SI1-M155: DESIGN.md allows no icons"},
        "roadmap": {"as_of": road["as_of"], "counts": rc, "caveat": road["caveat"]},
    }
    return data


def render(data: dict) -> str:
    body = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("</", "<\\/")
    return (
        "/* Generated by tests/js/make_board_data.py from docs/impl/IMP35/SI1_message_register.snapshot.tsv, web/data/roadmap.json and web/js/app.js.\n"
        " * Do not edit by hand: a test regenerates it. Content of the case board preview (IMP35). No network, no key, no account. All case data is SYNTHETIC. */\n"
        "(function (root) {\n"
        '  "use strict";\n'
        f"  root.GenoarchBoardData = {body};\n"
        '  if (typeof module === "object" && module.exports) module.exports = root.GenoarchBoardData;\n'
        '})(typeof globalThis !== "undefined" ? globalThis : this);\n'
    )


def main(out_root: Path | None = None) -> Path:
    base = Path(out_root) if out_root else ROOT
    target = base / OUT_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(build()), encoding="utf-8")
    return target


if __name__ == "__main__":
    path = main(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f"wrote {path}")
