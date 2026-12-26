"""Static checks for the SI1 screens of IMP100 (spec SI1; tasks SI1-T01, SI1-T02, SI1-T16, SI1-T18): the shared core, the stylesheet and every page web/si1_*.html.

The pages are release-R1 previews that connect to nothing and show a SYNTHETIC case. These tests read files only and start no browser and no server; the Node and
jsdom tests of the same pages (tests/js/si1_*_check.mjs) run from the last test here and skip when node or jsdom is missing. Every page found under web/ is held to
the same rules, so a screen added later is checked without a new test. Set GENOARCH_PLANNING_DIR to the folder that holds stages/ to check each label against the spec.
"""
# ruff: noqa: E501  (wording lists, regular expressions and docstring lines read better on one line, as in tests/core/test_board_static.py)
from __future__ import annotations

import csv
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
CSS = WEB / "css" / "si1_screens.css"
CORE = WEB / "js" / "si1_core.js"
HARNESS = ROOT / "tests" / "js" / "si1_harness.mjs"
BOARD_DATA = WEB / "js" / "board_data.js"
PLANNING_DIR = os.environ.get("GENOARCH_PLANNING_DIR", "")

# Accepted departures of the label test (VER33E-001), recorded in the way make_si1_pages.py records HELD and CHANGED rows. Each key is (page, string path, first 70 characters of the
# text); the value is (the scope-guard row and the commit that worded the text, the reason). The wording follows the scope guard and the SI1 wireframe keeps the older wording, so
# the label is not in the wireframe that its source names. The label test fails for every other missing label, and for a departure that is obsolete (the text is now in the
# wireframe, or is no longer in the page data). Whether the owner would rather change the wireframe (and drop these) is an owner question: see FIX12B-O01 in the owner additions.
_OLDER = "the wording follows the scope guard; the wireframe evidence_drawer keeps the older wording"
LABEL_DEPARTURES = {
    ("si1_evidence.html", "sections[0].blocks[0].blocks[3]", "With the case's own paper in the index (inflated by source-publication"): ("SCOPE03-001, commit 672d057", _OLDER),
    ("si1_evidence.html", "sections[0].blocks[0].blocks[4]", "The count 1,856 is 0.9692 of 1,915, rounded; both bin figures come fro"): ("SCOPE03-001, commit 672d057", _OLDER),
    ("si1_evidence.html", "sections[2].blocks[1].items[0].text", "Research prioritisation of candidate diseases and genes for undiagnose"): ("SCOPE03-012, commit af4cc02", _OLDER),
}


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


gen = _load(ROOT / "docs" / "impl" / "IMP100" / "make_si1_pages.py", "_imp100_make_si1_pages")
static = _load(ROOT / "tests" / "core" / "test_web_static.py", "_imp100_web_static_helpers")
NODE = shutil.which("node")


def pages() -> list[Path]:
    return sorted(WEB.glob("si1_*.html"))


def screen_of(page: Path) -> str:
    return page.stem.removeprefix("si1_")


def my_files() -> list[Path]:
    found = [*WEB.glob("si1_*.html"), *(WEB / "js").glob("si1_*.js"), *(WEB / "css").glob("si1_*.css"), *(WEB / "data").glob("si1_*.synthetic.json")]
    found += [*(ROOT / "tests" / "js").glob("si1_*.mjs"), *(ROOT / "tests" / "core").glob("test_si1_*_static.py")]
    found += [p for p in (ROOT / "docs" / "impl" / "IMP100").rglob("*") if p.is_file()]
    return sorted(found)


def run_node(code: str, *args: str) -> dict:
    out = subprocess.run([NODE, "-e", code, str(ROOT), *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


NODE_VALIDATE = r"""
const fs = require('fs'), vm = require('vm'), path = require('path');
const root = process.argv[1]; const names = JSON.parse(process.argv[2]);
const Core = require(path.join(root, 'web/js/si1_core.js'));
const out = {};
for (const n of names) {
  const ctx = {}; ctx.globalThis = ctx; vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(root, 'web/js/si1_' + n + '_data.js'), 'utf8'), ctx);
  const d = ctx.GenoarchSi1Data[n]; const v = Core.validateScreen(d);
  out[n] = { ok: v.ok, errors: v.errors, strings: Core.walkStrings(d), data: JSON.parse(JSON.stringify(d)) };
}
process.stdout.write(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def validated() -> dict:
    if not NODE:
        pytest.skip("node is not installed")
    names = [screen_of(p) for p in pages()]
    return run_node(NODE_VALIDATE, json.dumps(names)) if names else {}


# ------------------------------------------------------------------ the stylesheet: tokens, contrast, targets (SI1-T01)
def tokens() -> dict[str, str]:
    return dict(re.findall(r"--s1-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6});", CSS.read_text(encoding="utf-8")))


def luminance(hexcolour: str) -> float:
    rgb = [int(hexcolour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


TEXT_PAIRS = [("ink", "bg"), ("ink", "surface"), ("ink", "accent-tint"), ("ink", "warn-tint"), ("ink-2", "bg"), ("ink-2", "surface"), ("ink-3", "bg"), ("ink-3", "surface"), ("accent", "bg"), ("accent", "accent-tint"), ("warn", "bg"), ("warn", "warn-tint")]
BORDER_PAIRS = [("rule-strong", "bg"), ("ink-3", "bg"), ("accent", "bg"), ("warn", "bg"), ("warn", "warn-tint"), ("accent", "accent-tint"), ("ink", "bg")]


def test_the_stylesheet_has_the_eleven_tokens_and_the_one_spec_change():
    t = tokens()
    assert set(t) == {"bg", "surface", "ink", "ink-2", "ink-3", "rule", "rule-strong", "accent", "accent-tint", "warn", "warn-tint"}
    assert t["ink-3"] == "#5f666f"  # SI1 section 4.12: the one proposed change to the Step 1 palette


@pytest.mark.parametrize(("fg", "bg"), TEXT_PAIRS)
def test_text_pairs_reach_4_5_to_1(fg, bg):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 4.5, (fg, bg, ratio(t[fg], t[bg]))


@pytest.mark.parametrize(("fg", "bg"), BORDER_PAIRS)
def test_border_and_focus_pairs_reach_3_to_1(fg, bg):
    t = tokens()
    assert ratio(t[fg], t[bg]) >= 3.0, (fg, bg, ratio(t[fg], t[bg]))


def test_the_stylesheet_has_target_sizes_a_focus_ring_and_no_animation_icon_shadow_or_gradient():
    css = CSS.read_text(encoding="utf-8")
    assert re.search(r"\.s1-btn \{[^}]*min-height: 28px", css) and re.search(r"@media \(max-width: 860px\) \{[^}]*min-height: 44px", css, re.S)
    assert re.search(r":focus-visible \{ outline: 2px solid var\(--s1-accent\)", css)
    assert "prefers-reduced-motion: reduce" in css and "forced-colors: active" in css and "@media print" in css
    body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for banned in ("box-shadow", "text-shadow", "gradient", "@keyframes", "url(", "@import", "@font-face"):
        assert banned not in body, banned
    assert "transition: none" in body and "animation: none" in body  # the only transition and animation words are the reduced-motion reset


def test_state_is_never_colour_alone_every_result_variant_has_a_border_style():
    css = CSS.read_text(encoding="utf-8")
    for outcome, style in (("refused", "double"), ("approximate", "dashed"), ("exact", "solid")):
        assert re.search(rf'\[data-outcome="{outcome}"\][^{{]*\{{[^}}]*border: [^;]*{style}', css), outcome


# ------------------------------------------------------------------ the scripts: no network, no storage, no markup sink (SI1-T16, SI1-T18)
FORBIDDEN = [
    "inner" + "HTML", "outer" + "HTML", "insertAdjacent" + "HTML", "document." + "write", "ev" + "al(", "new Func" + "tion", "console" + ".", "window." + "open", "XMLHttp" + "Request", "Web" + "Socket",
    "Event" + "Source", "send" + "Beacon", "import" + "Scripts", "local" + "Storage", "session" + "Storage", "indexed" + "DB", "document." + "cookie", "navigator." + "storage", "caches." + "open", "caches." + "match",
]


def test_every_si1_script_is_free_of_network_storage_markup_and_console_code():
    scripts = sorted((WEB / "js").glob("si1_*.js"))
    assert CORE in scripts
    for path in scripts:
        text = path.read_text(encoding="utf-8")
        assert [token for token in FORBIDDEN if token in text] == [], path.name
        assert static.script_problems(text) == [], path.name
        assert not re.search(r"\b(?:fetch|import)\s*\(", text), path.name
        assert not re.search(r"\blocation\s*(?:\.|=)|\bhistory\s*\.", text), path.name


def test_no_script_ever_ticks_a_box_or_presets_a_decision():
    """Mechanism equals action: a script that sets a box ticked, picks a radio or presses a button for the visitor would automate a human decision."""
    for path in sorted((WEB / "js").glob("si1_*.js")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\.checked\s*=[^=]", text), path.name
        assert not re.search(r"\.click\s*\(", text), path.name
        assert not re.search(r"\bdispatchEvent\s*\(", text), path.name
        assert "setAttribute(\"checked\"" not in text and "defaultChecked" not in text, path.name


def _declared_defaults(node, found, where):
    if isinstance(node, dict):
        if node.get("checked") is True:
            found.append((where, node.get("id")))
        for value in node.values():
            _declared_defaults(value, found, where)
    elif isinstance(node, list):
        for value in node:
            _declared_defaults(value, found, where)


def test_the_only_declared_default_is_latest_releases_for_the_as_of_mode():
    """No screen data may tick a box or pick a choice for the visitor, except the as-of mode, whose default is the one the spec gives (latest releases)."""
    found: list[tuple[str, str | None]] = []
    for path in sorted((WEB / "data").glob("si1_*.synthetic.json")):
        _declared_defaults(json.loads(path.read_text(encoding="utf-8")), found, path.name)
    allowed = [("si1_asof.synthetic.json", "latest")] if (WEB / "data" / "si1_asof.synthetic.json").exists() else []
    assert found == allowed


def test_the_preview_sentences_are_the_ones_the_generator_prints():
    if not NODE:
        pytest.skip("node is not installed")
    preview = run_node("const C=require(require('path').join(process.argv[1],'web/js/si1_core.js'));process.stdout.write(JSON.stringify({p:C.PREVIEW,r:C.RUO_LINE}))")
    assert preview["r"] == gen.RUO_LINE
    assert preview["p"]["footer"] == gen.PREVIEW_FOOTER and preview["p"]["noscript"] == gen.NOSCRIPT
    assert len(preview["p"]) <= 8  # the only sentences written for the preview; everything else is the register's, a spec label or a wireframe label
    assert all(v.strip() for v in preview["p"].values())


# ------------------------------------------------------------------ the register is copied word for word, held rows are refused
def register() -> dict[str, list[str]]:
    rows = list(csv.reader(gen.REGISTER.read_text(encoding="utf-8").splitlines(), delimiter="\t"))
    return {r[0]: r for r in rows[1:]}


def test_the_generator_refuses_a_held_a_changed_and_a_text_less_message(tmp_path, monkeypatch):
    rows = gen.register_rows()
    for mid in ("SI1-M003", "SI1-M134", "SI1-M004", "SI1-M129"):
        assert mid in gen.HELD or mid in gen.CHANGED or rows[mid]["text"] == gen.NO_TEXT, mid
    assert gen.HELD == {"SI1-M003", "SI1-M031", "SI1-M085", "SI1-M041", "SI1-M134", "SI1-M138", "SI1-M153", "SI1-M157", "SI1-M163"}
    assert gen.CHANGED == {"SI1-M004", "SI1-M005", "SI1-M007", "SI1-M008"}
    monkeypatch.setattr(gen, "ROOT", tmp_path)
    (tmp_path / "web" / "data").mkdir(parents=True)
    for mid in ("SI1-M134", "SI1-M004", "SI1-M129", "SI1-M999"):
        (tmp_path / "web" / "data" / "si1_gate.synthetic.json").write_text(json.dumps({"sections": [{"blocks": [{"type": "message", "message": mid}]}]}))
        with pytest.raises(SystemExit):
            gen.build_data("gate", rows)


def test_the_held_and_changed_lists_still_match_the_case_board_statuses_when_that_page_is_present():
    if not BOARD_DATA.is_file():
        pytest.skip("the case board data file is not in this tree")
    body = BOARD_DATA.read_text(encoding="utf-8")
    start = body.index("root.GenoarchBoardData = ") + len("root.GenoarchBoardData = ")
    data = json.loads(body[start : body.index(";\n  if (typeof module")].replace("<\\/", "</"))
    status = {m["id"]: m["status"] for m in data["messages"]}
    assert {i for i, s in status.items() if s == "HELD"} == gen.HELD
    assert {i for i, s in status.items() if s == "CHANGED"} == gen.CHANGED


# ------------------------------------------------------------------ every page
@pytest.mark.parametrize("page", pages(), ids=lambda p: p.name)
def test_page_shell_csp_landmarks_and_scripts(page):
    text = page.read_text(encoding="utf-8")
    screen = screen_of(page)
    assert screen in gen.SCREENS
    parsed = static.parse(page)
    assert static.remote_resources(parsed) == []
    assert f'<meta http-equiv="Content-Security-Policy" content="{gen.CSP}">' in text
    assert '<html lang="en">' in text and 'name="viewport"' in text and 'name="referrer" content="no-referrer"' in text
    assert re.findall(r'<script src="([^"]+)"></script>', text) == [f"js/si1_{screen}_data.js", "js/si1_core.js", f"js/si1_{screen}.js"]
    assert re.findall(r'<link rel="stylesheet" href="([^"]+)">', text) == ["css/app.css", "css/si1_screens.css"]
    assert "<script>" not in text and "<style" not in text and not re.search(r"\sstyle=|\son[a-z]+=", text)
    assert text.index('class="skip"') < text.index("<header")  # the skip link is the first thing a keyboard visitor reaches
    assert '<main id="s1-main" tabindex="-1">' in text and 'id="s1-body"' in text and 'id="s1-live"' in text and 'role="status" aria-live="polite"' in text
    assert f"<noscript><p class=\"s1-status\">{gen.NOSCRIPT}</p></noscript>" in text
    assert f'<p class="ruo-footer">{gen.RUO_LINE}</p>' in text and f'<p class="meta">{gen.PREVIEW_FOOTER}</p>' in text
    assert re.search(r"<title>(.*?)</title>", text).group(1) == gen.SCREENS[screen]["title"]
    assert "<h1" not in text  # the one heading comes from the data, so the page has exactly one


def test_no_two_pages_share_a_title_with_each_other_or_with_the_rest_of_the_site():
    seen: dict[str, str] = {}
    for page in sorted(WEB.glob("*.html")):
        title = re.search(r"<title>(.*?)</title>", page.read_text(encoding="utf-8"), re.S).group(1).strip()
        assert title not in seen, f"{page.name} and {seen[title]} both read {title!r}"
        seen[title] = page.name


@pytest.mark.parametrize("page", pages(), ids=lambda p: p.name)
def test_committed_page_and_data_script_are_the_generator_output(page):
    built = gen.build_all()
    screen = screen_of(page)
    for rel in (f"web/si1_{screen}.html", f"web/js/si1_{screen}_data.js"):
        assert (ROOT / rel).read_bytes() == built[rel].encode("utf-8"), rel
        assert (ROOT / rel).read_bytes().isascii() or rel.endswith(".html")
    assert b"</script" not in (WEB / "js" / f"si1_{screen}_data.js").read_bytes().lower()


@pytest.mark.parametrize("page", pages(), ids=lambda p: p.name)
def test_data_is_valid_synthetic_and_every_string_has_a_source(page, validated):
    screen = screen_of(page)
    v = validated[screen]
    assert v["ok"], v["errors"]
    source = json.loads((WEB / "data" / f"si1_{screen}.synthetic.json").read_text(encoding="utf-8"))
    assert source["synthetic_notice"] == "SYNTHETIC, not a real person"
    assert {k: x for k, x in v["data"].items() if k != "messages"} == source
    kinds = {"spec": 0, "wireframe": 0, "preview": 0}
    for s in v["strings"]:
        kind = "preview" if s["source"] == "PREVIEW" else "wireframe" if s["source"].startswith("SI1 wireframe") else "spec"
        kinds[kind] += 1
        assert re.fullmatch(r"SI1 \d+(?:\.\d+)?|SI1 wireframe [a-z_]+|PREVIEW", s["source"]), s
    assert sum(kinds.values()) == len(v["strings"]) > 0


@pytest.mark.parametrize("page", pages(), ids=lambda p: p.name)
def test_embedded_register_rows_are_the_registers_text_word_for_word(page, validated):
    reg = register()
    rows = validated[screen_of(page)]["data"]["messages"]
    assert rows, "a screen uses at least one register message"
    for row in rows:
        r = reg[row["id"]]
        assert (row["text"], row["code"], row["spec"], row["step"]) == (r[3], r[2], r[1], r[5]), row["id"]
        assert row["id"] not in gen.HELD and row["id"] not in gen.CHANGED and r[3] != gen.NO_TEXT


@pytest.mark.parametrize("page", pages(), ids=lambda p: p.name)
def test_labels_are_found_in_the_spec_or_the_named_wireframe(page, validated):
    if not PLANNING_DIR:
        pytest.skip("set GENOARCH_PLANNING_DIR to the folder that holds stages/ to check each label against the spec")
    stages = Path(PLANNING_DIR) / "stages"
    spec = (stages / "SI1 - Case board and front-end design.md").read_text(encoding="utf-8")

    def flat(t: str) -> str:
        return re.sub(r"\s+", " ", t).strip()

    def wire(name: str) -> str:
        body = re.sub(r"<style.*?</style>|<script.*?</script>", "", (stages / "SI1_examples" / f"{name}.synthetic.html").read_text(encoding="utf-8"), flags=re.S)
        return flat(html.unescape(re.sub(r"<[^>]+>", " ", body)))

    spec_flat, cache = flat(spec), {}
    missing = []
    for s in validated[screen_of(page)]["strings"]:
        if s["source"] == "PREVIEW":
            continue
        hay = spec_flat if not s["source"].startswith("SI1 wireframe") else cache.setdefault(s["source"], wire(s["source"].split()[-1]))
        pattern = re.sub(r"\\\{[^}]*\\\}", ".+?", re.escape(flat(s["text"])))
        if not re.search(pattern, hay):
            missing.append((s["path"], s["text"][:70], s["source"]))
    accepted = {k[1:] for k in LABEL_DEPARTURES if k[0] == page.name}
    assert [m for m in missing if m[:2] not in accepted] == []
    assert sorted(accepted - {m[:2] for m in missing}) == [], "obsolete departure: the text is now in the wireframe or is no longer in the page data"


def test_every_recorded_label_departure_is_a_wireframe_string_of_its_page_with_a_row_and_a_reason(validated):
    for (page, path, start), (row, reason) in LABEL_DEPARTURES.items():
        strings = validated[page.removeprefix("si1_").removesuffix(".html")]["strings"]
        found = [s for s in strings if s["path"] == path and s["text"][:70] == start]
        assert len(found) == 1 and found[0]["source"].startswith("SI1 wireframe"), (page, path)
        assert re.fullmatch(r"SCOPE03-\d{3}, commit [0-9a-f]{7}", row) and len(reason) > 20, (page, path)


# ------------------------------------------------------------------ nothing personal, nothing remote, no workspace path (identifier hygiene)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
KEYS = re.compile("|".join(["hf" + r"_[A-Za-z0-9]{16,}", "gh" + r"[pousr]_[A-Za-z0-9]{16,}", "sk" + r"-[A-Za-z0-9]{16,}", "AI" + r"za[A-Za-z0-9_-]{16,}"]))
HOSTS = ("home/" + "claude", "/ro" + "ot/", "/tm" + "p/", "idm." + "oclc", "ezp" + "roxy")


def test_no_new_file_holds_an_address_a_key_prefix_a_proxy_host_or_a_workspace_path():
    files = [p for p in my_files() if p.suffix != ".pyc"]
    assert len(files) >= 5
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        assert not KEYS.search(text), path.name
        if path.name != Path(__file__).name:
            assert [h for h in HOSTS if h in text] == [], path.name
        if path.suffix in {".html", ".js", ".css", ".json"}:
            assert [u for u in re.findall(r"https?://[^\s\"'<>)]+", text) if "www.w3.org/2000/svg" not in u] == [], path.name


# ------------------------------------------------------------------ the Node and jsdom tests of the pages
def test_the_node_tests_of_the_screens_pass():
    node_tests = sorted((ROOT / "tests" / "js").glob("si1_*_check.mjs"))
    if not NODE or not node_tests:
        pytest.skip("node or the node tests are missing")
    env = {**os.environ}
    run = subprocess.run([NODE, "--test", *map(str, node_tests)], capture_output=True, text=True, env=env, cwd=ROOT)
    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-1000:]
    assert re.search(r"# fail 0", run.stdout), run.stdout[-1500:]
