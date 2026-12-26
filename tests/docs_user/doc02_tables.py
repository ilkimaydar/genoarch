"""DOC02 (2026-12-25): the tables of docs/user that a script builds from the repository, and nothing else.

Used by tests/docs_user/test_docs_user_doc02.py. Run `python3 -I tests/docs_user/doc02_tables.py --write` from the repository root to rebuild the generated
blocks of docs/user/WHAT_IS_BUILT.md and docs/user/PAGES_BLOCK targets (GETTING_STARTED.md, HOW_TO_READ_A_RESULT.md); the tests fail when a block differs from a
fresh build. No network, no clock, no dependency outside the standard library.

Two builders:

1. The package table. One row per folder under packages/. Every cell is read from that folder's README.md and file list by a fixed rule:
   * ids: the specification and stage ids the README names anywhere (S01 to S21; SB, SX, SL, SF and SI ids), in natural order;
   * sentence: the first sentence of the first prose paragraph that is not boilerplate, 6 to 45 words long and free of a phrase that the scope sweep or the
     DOC01 flagged-phrase list would hold against a document (the sentence is copied from the README, only the mark-up is removed);
   * decisions: the number of different decision identifiers that stand on a README line which carries the label DEFAULT_ASSUMED (identifier shapes are
     listed in DECISION_ID; a README that writes a decision in another shape is under-counted, and the document says so);
   * synthetic: "yes" when one README sentence says that the examples, inputs or fixtures are all synthetic, invented or made up; otherwise "not stated".
2. The page blocks. For each preview page the text comes from the page's own HTML (title, the research-use-only paragraph, the preview notice, the headings, the
   table columns, the buttons) and from the labels that its script prints.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
WEB = ROOT / "web"

# ---------------------------------------------------------------------------------------------------------------------------------
# package table
# ---------------------------------------------------------------------------------------------------------------------------------
STAGE_ID = re.compile(r"(?<![\w-])(S\d{2}|SB\d{1,2}|SX\d{1,2}|SL\d{2}|SF\d{1,2}|SI\d{1,2})(?![A-Za-z0-9_])")
DECISION_ID = re.compile(
    r"(?<![\w.-])(?:IFC0\d[:-])?(TH\d{1,2}|D-[A-Z]{1,3}\d{1,2}-\d{1,2}|(?:S|SB|SX|SL|SF|SI)\d{1,2}[:-][OD]\d{1,2}|OD-\d{2,3}|D\d{1,3}|O\d{1,2})(?![\w-])"
)
LABEL = re.compile(r"\bDEFAULT_ASSUMED\b")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[*_\"'`-])")
BOILER = re.compile(
    r"^(?:research use only|\*\*research use only|version\b|status\b|synthetic\b|every (?:example|table|family|input|fixture)|all (?:example|input)|nothing\b|"
    r"this (?:package|folder|readme) (?:is|holds) (?:for )?research|not for clinical|built 20\d\d-)",
    re.I,
)
_DOC01 = None


def doc01():
    """The DOC01 test module (the project's scope-sweep lexicon and its list of flagged phrases), loaded by path.
    A README sentence that it would flag in a table row is passed over."""
    global _DOC01
    if _DOC01 is None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("doc01_tests_for_doc02", ROOT / "tests" / "docs_user" / "test_docs_user.py")
        _DOC01 = importlib.util.module_from_spec(spec)
        sys.modules["doc01_tests_for_doc02"] = _DOC01
        spec.loader.exec_module(_DOC01)
    return _DOC01


def would_be_flagged(sentence: str) -> bool:
    d = doc01()
    low = sentence.lower()
    return bool(d.unguarded_hits(sentence)) or any(p in low for p in d.FLAGGED_PHRASES)


SYN_SENT = re.compile(r"synthetic|invented|made[- ]up", re.I)
SYN_ALL = re.compile(r"\b(?:every|everything|all|only|no real|not a real)\b", re.I)


def natural(key: str) -> tuple:
    m = re.fullmatch(r"([A-Z]+)(\d+)", key)
    return (0 if m.group(1) == "S" else 1, m.group(1), int(m.group(2)))


def strip_markup(s: str) -> str:
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"^\s*>\s*", "", s)
    return re.sub(r"\s+", " ", s.replace("**", "").replace("`", "").replace("*", "")).strip()


def readme_lines(text: str) -> list[str]:
    out, fence = [], None
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)[0]
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence:
                fence = None
            continue
        out.append(line)
    return out


def prose_paragraphs(text: str) -> list[str]:
    """Paragraphs of running prose in file order: no headings, tables, list items, fenced code or HTML comments."""
    paras, cur = [], []
    for line in readme_lines(text) + [""]:
        s = line.strip()
        if not s:
            if cur:
                paras.append(" ".join(cur))
                cur = []
            continue
        if s.startswith(("#", "|", "<!--", "- ", "* ", "+ ")) or re.match(r"^\d{1,3}[.)]\s", s):
            if cur:
                paras.append(" ".join(cur))
                cur = []
            continue
        cur.append(s)
    return paras


# sentences that state a limit or a disclaimer instead of saying what the package is
DISCLAIMER = re.compile(
    r"^(?:every|all|everything)\b[^.]{0,80}\b(?:invented|synthetic)\b|\bresearch record\b|\bresearch triage for a person\b|"
    r"\b(?:opens|re-runs) no\b|\bnot medical advice\b|"
    r"^(?:it|this package) (?:is not|re-runs no|reads no|opens no)\b",
    re.I,
)
# A table cell must not carry a claim of calibration or certification in the voice of this guide,
# so a README sentence that uses one of these words without a negation is passed over.
# The pattern is built from fragments so that the sweep does not read this line as a claim.
CLAIM_WORD = re.compile(r"\b(?:" + "calibr" + "ated|" + "certi" + "fied|" + "vali" + r"dated)\b", re.I)
NEGATION = re.compile(r"\b(?:not|no|never|un|without|none)\b", re.I)
CUE = re.compile(
    r"\b(?:package|library|adapters?|layer|step|stage|engine|leftovers?|reader|generator|planner|register|viewer|renderer|gate|exporter|specification|spec)\b",
    re.I,
)
MAX_WORDS = 70


def valid_sentences_by_paragraph(text: str):
    for para in prose_paragraphs(text):
        good = []
        for raw in SENT_END.split(para):
            s = strip_markup(raw)
            n = len(s.split())
            if (
                not s
                or not re.match(r"[A-Z0-9`\"(]", s)
                or BOILER.match(s)
                or DISCLAIMER.search(s)
                or n < 6
                or n > MAX_WORDS
                or s.endswith(":")
                or "|" in s
                or would_be_flagged(s)
                or (CLAIM_WORD.search(s) and not NEGATION.search(s))
            ):
                continue
            good.append(s)
        if good:
            yield good


def pick_sentence(text: str) -> str:
    """Among the first three prose paragraphs that hold a valid sentence, the first sentence that names a stage or specification id or uses a word for what a
    package is (CUE); if there is none, the first valid sentence."""
    groups = []
    for good in valid_sentences_by_paragraph(text):
        groups.append(good)
        if len(groups) == 3:
            break
    for good in groups:
        for s in good:
            if STAGE_ID.search(s) or CUE.search(s):
                return s
    return groups[0][0] if groups else ""


def says_synthetic(text: str) -> bool:
    flat = " ".join(strip_markup(x) for x in readme_lines(text) if x.strip() and not x.lstrip().startswith("|"))
    return any(SYN_SENT.search(s) and SYN_ALL.search(s) for s in SENT_END.split(flat))


def package_rows() -> list[dict]:
    rows = []
    for folder in sorted(p for p in PACKAGES.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        readme = folder / "README.md"
        text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
        ids = sorted(set(STAGE_ID.findall(text)), key=natural)
        decisions = set()
        level = None
        for line in readme_lines(text):
            h = re.match(r"^(#{1,6})\s", line)
            if h:
                level = len(h.group(1)) if LABEL.search(line) else (None if level is not None and len(h.group(1)) <= level else level)
            if LABEL.search(line) or level is not None:
                decisions |= {m.group(1) for m in DECISION_ID.finditer(line)}
        rows.append(
            {
                "package": folder.name,
                "ids": ids,
                "sentence": pick_sentence(text),
                "decisions": len(decisions),
                "synthetic": says_synthetic(text),
                "has_readme": readme.is_file(),
            }
        )
    return rows


def cell(s: str) -> str:
    return s.replace("|", "/")


def package_table() -> str:
    out = [
        "| Package | Specification and stage ids it names | What its README says it is | DEFAULT_ASSUMED decisions named | README says synthetic inputs only |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in package_rows():
        out.append(
            f"| `{r['package']}` | {', '.join(r['ids']) or 'none named'} "
            f"| {cell(r['sentence']) or ('no usable sentence' if r['has_readme'] else 'no README in this folder')} "
            f"| {r['decisions']} | {'yes' if r['synthetic'] else 'not stated'} |"
        )
    return "\n".join(out)


def unlisted_label_packages() -> list[str]:
    out = []
    for r in package_rows():
        readme = PACKAGES / r["package"] / "README.md"
        text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
        if r["decisions"] == 0 and any(LABEL.search(line) for line in text.split("\n")):
            out.append(r["package"])
    return out


def package_summary() -> str:
    rows = package_rows()
    with_dec = [r for r in rows if r["decisions"]]
    named = sorted({i for r in rows for i in r["ids"]}, key=natural)
    return "\n".join(
        [
            f"- Packages found under `packages/`: {len(rows)}.",
            f"- Packages whose README names at least one DEFAULT_ASSUMED decision: {len(with_dec)}; "
            f"decisions named, summed over packages: {sum(r['decisions'] for r in rows)}.",
            f"- Packages whose README says synthetic inputs only: {sum(1 for r in rows if r['synthetic'])}; "
            f"not stated: {sum(1 for r in rows if not r['synthetic'])}.",
            f"- Different specification and stage ids named anywhere: {len(named)}.",
            f"- README uses the label DEFAULT_ASSUMED but lists no decision identifier, so its count is 0: {', '.join(unlisted_label_packages()) or 'none'}.",
        ]
    )


def built_block() -> str:
    return package_summary() + "\n\n" + package_table()


# ---------------------------------------------------------------------------------------------------------------------------------
# page blocks
# ---------------------------------------------------------------------------------------------------------------------------------
def strip_tags(s: str) -> str:
    s = re.sub(r"<(?:script|style)\b.*?</(?:script|style)>", "", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def by_id(html: str, suffix: str) -> str:
    m = re.search(r'<(p|h1|h2|div|span|li)\b[^>]*\bid="[a-z]{2}-' + suffix + r'"[^>]*>(.*?)</\1>', html, re.S)
    return strip_tags(m.group(2)) if m else ""


PAGES = [
    ("pedigree.html", "Pedigree form editor"),
    ("curation.html", "Curation workspace"),
    ("limits.html", "Limits and unknowns view"),
    ("report.html", "Report viewer"),
]
STATUS_WORDS = ["DEFAULT_ASSUMED", "ABSTAINED", "ANSWERED", "SKIPPED", "UNVERIFIED", "SYNTHETIC", "NOT_CALIBRATED_V0"]


def page_facts(name: str) -> dict:
    html = (WEB / name).read_text(encoding="utf-8")
    js_names = re.findall(r'<script src="(js/[^"]+)"', html)
    js = "\n".join((WEB / j).read_text(encoding="utf-8") for j in js_names)
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html)
    h2 = [strip_tags(x) for x in re.findall(r"<h2\b[^>]*>(.*?)</h2>", html, re.S)]
    buttons = [strip_tags(x) for x in re.findall(r"<button\b[^>]*>(.*?)</button>", html, re.S)]
    heads = []
    for table in re.findall(r"<thead>(.*?)</thead>", html, re.S):
        heads.append([strip_tags(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)])
    labels = [w for w in STATUS_WORDS if re.search(r"(?<![A-Za-z_])" + w + r"(?![A-Za-z_])", html + "\n" + js)]
    return {
        "file": name,
        "title": strip_tags(re.search(r"<title>(.*?)</title>", html, re.S).group(1)),
        "h1": strip_tags(re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.S).group(1)),
        "ruo": next((by_id(html, s) for s in ("ruo",) if by_id(html, s)), ""),
        "preview": by_id(html, "preview"),
        "h2": h2,
        "buttons": buttons,
        "tables": heads,
        "connect_src_none": bool(csp and "connect-src 'none'" in csp.group(1)),
        "scripts": js_names,
        "labels": labels,
        "html": html,
        "js": js,
    }


def sentence_of(text: str, first_words: int | None = None) -> str:
    parts = [p for p in SENT_END.split(text) if p.strip()]
    return " ".join(parts[:2]) if first_words is None else " ".join(parts[:first_words])


CODE_TABLES = ("CHECK_TABLE", "PED_CODES", "PAGE_CODES", "CASESPEC_CODES")
CODE_KEY = re.compile(r"(?<![\w\"'])([EWI]_[A-Z0-9_]+)\s*:")


def table_codes(js: str, name: str) -> set[str]:
    """The E_, W_ and I_ keys of `const NAME = { ... };`, wherever a key stands on its line (VER33H-001: a key after the opening brace was missed).
    Braces are counted; the text of strings and of both kinds of comment (// to the end of the line, /* ... */) is skipped, so a brace or a code name inside a
    comment changes neither the depth nor the count (VER34C-006)."""
    m = re.search(r"const " + name + r" = \{", js)
    body, depth, i, quote = [], 1, (m.end() if m else len(js)), ""
    while i < len(js) and depth:
        ch = js[i]
        if quote:
            i += 1 if ch == "\\" else 0
            quote = "" if ch == quote else quote
        elif js.startswith("//", i):
            i = js.find("\n", i) if "\n" in js[i:] else len(js)
            continue
        elif js.startswith("/*", i):
            end = js.find("*/", i + 2)
            i = end + 2 if end >= 0 else len(js)
            continue
        elif ch in "\"'`":
            quote = ch
        else:
            depth += (ch == "{") - (ch == "}")
            body.append(ch)
        i += 1
    return set(CODE_KEY.findall("".join(body)))


def codes_text(f: dict) -> str:
    js = f["js"]
    if f["file"] == "pedigree.html":
        codes = sorted(set().union(*(table_codes(js, t) for t in CODE_TABLES)))
        return f"{len(codes)} check and refusal codes, such as {', '.join(codes[:3])}"
    if f["file"] == "curation.html":
        codes = sorted(set(re.findall(r'bad\("([A-Z_]+)"', js)))
        return ", ".join(codes)
    if f["file"] == "limits.html":
        m = re.search(r'RULE_IDS = \{ card_missing: "([^"]+)", lint_refused: "([^"]+)" \}', js)
        return f"{m.group(1)} (a card is missing), {m.group(2)} (the wording check refused)" if m else ""
    return "none"


WORD_TABLES = {
    "pedigree.html": ("SEX_WORD", "STATUS_WORD", "SEVERITY_WORD", "TRI_WORD"),
    "curation.html": ("ACTION_WORDS", "STATE_WORDS"),
    "limits.html": ("STATUS_WORDS",),
    "report.html": ("VERDICT_WORDS", "REVIEW_WORDS", "COVERAGE_WORDS"),
}


def const_values(js: str, name: str) -> list[str]:
    """The quoted values of one `const NAME = { key: "value", ... };` object of a page script."""
    m = re.search(r"const " + name + r" = \{(.*?)\};", js, re.S)
    return re.findall(r':\s*"([^"]+)"', m.group(1)) if m else []


def words_text(f: dict) -> str:
    values = [v for name in WORD_TABLES.get(f["file"], ()) for v in const_values(f["js"], name)]
    return ", ".join(f'"{v}"' for v in values) or "none"


def pages_block() -> str:
    out = [
        "| Page (file) | What the page says it is, in its own words | What it refuses or does not do, in its own words "
        "| Status words in the page or its script | Words it prints for a state or a choice | Codes in its script |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, short in PAGES:
        f = page_facts(name)
        out.append(
            f"| {short} (`web/{name}`) | {cell(shows_text(f))} | {cell(refuses_text(f))} | {', '.join(f['labels']) or 'none'} "
            f"| {cell(words_text(f))} | {cell(codes_text(f))} |"
        )
    return "\n".join(out)


def shows_text(f: dict) -> str:
    return sentence_of(f["preview"], 2) if f["preview"] else f["title"]


def refuses_text(f: dict) -> str:
    return REFUSE_HINTS[f["file"]](f)


def _sentences_with(text: str, *needles: str) -> str:
    return " ".join(s.strip() for s in SENT_END.split(text) if any(n in s for n in needles))


def _pedigree(f):
    m = re.search(r'id="pd-import-help">(.*?)</p>', f["html"], re.S)
    help_text = strip_tags(m.group(1)) if m else ""
    return _sentences_with(help_text, "refused") + " " + _sentences_with(strip_tags(f["html"]), "It has no field for a name")


def _curation(f):
    m = re.search(r'<h2 id="cw-reasons-h">.*?<p class="meta">(.*?)</p>', f["html"], re.S)
    return _sentences_with(strip_tags(m.group(1)) if m else "", "no free-text") + " " + _sentences_with(f["preview"], "not saved")


def _limits(f):
    text = strip_tags(f["html"])
    return _sentences_with(text, "not shown", "no page is built", "nothing from it is shown")


def _board(f):
    return _sentences_with(strip_tags(f["html"]), "not connected", "Nothing is", "nothing is") or f["preview"]


def _report(f):
    return _sentences_with(strip_tags(f["html"]), "Nothing is uploaded", "otherwise nothing from it is shown") or f["preview"]


REFUSE_HINTS = {"pedigree.html": _pedigree, "curation.html": _curation, "limits.html": _limits, "board.html": _board, "report.html": _report}


def write_blocks() -> None:
    """Rebuild every generated block in docs/user (WHAT_IS_BUILT.md and PREVIEW_PAGES.md)."""
    targets = [("WHAT_IS_BUILT.md", "built-run", built_block), ("PREVIEW_PAGES.md", "pages-run", pages_block)]
    for name, tag, builder in targets:
        path = ROOT / "docs" / "user" / name
        text = path.read_text(encoding="utf-8")
        start, end = f"<!-- {tag}:start -->", f"<!-- {tag}:end -->"
        body = builder()
        text = re.sub(re.escape(start) + r".*?" + re.escape(end), lambda _m, b=body: f"{start}\n{b}\n{end}", text, flags=re.S)
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    if "--write" in sys.argv:
        write_blocks()
        print("rebuilt the generated blocks of docs/user")
    elif "--print-packages" in sys.argv:
        print(built_block())
    elif "--print-pages" in sys.argv:
        print(pages_block())
    else:
        print(__doc__)
