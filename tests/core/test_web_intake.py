"""The case intake page (web/intake.html, css/intake.css, js/intake.js, js/intake_rules.js): no remote resources, no network or storage API beyond
the allowed few, and static accessibility checks. Nothing here starts a browser and nothing touches the network.

The no-remote-resource rules are the ones tests/core/test_web_static.py applies to the analysis page: its helpers are loaded from that file by path
(they are not re-implemented here). What a real browser does with the page is checked by tests/browser/test_intake_browser.py (opt-in).
"""
from __future__ import annotations

import gzip
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
CHECK = ROOT / "tests" / "js" / "intake_rules_check.mjs"


def _load_helpers():
    spec = importlib.util.spec_from_file_location("web_static_helpers", ROOT / "tests" / "core" / "test_web_static.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["web_static_helpers"] = mod
    spec.loader.exec_module(mod)
    return mod


STATIC = _load_helpers()

# A9 Appendix A (draft copy, needs attorney review) with the product name filled in. Kept as a literal so that a change is a visible diff.
A9_NOTICE = [
    "RESEARCH USE ONLY — NOT FOR CLINICAL USE",
    "Genoarch is a research tool for generating hypotheses about biological mechanism in rare and undiagnosed disease. It is intended for use by researchers. "
    "It is not intended to diagnose, cure, mitigate, treat or prevent any disease in any individual, "
    "and not for use in clinical care or in any time-critical decision.",
    "Genoarch is not a medical device. It has not been reviewed, cleared or approved by the US Food and Drug Administration or any other regulator, "
    "and has not been clinically validated.",
    "Outputs are ranked hypotheses generated from public databases and statistical models. They are frequently incomplete and may be wrong. "
    "Each is shown with the evidence and sources that produced it so you can review that basis yourself. "
    "No output should be used to make a decision about any patient.",
    "Do not enter protected health information, personally identifiable information, or any data you are not authorised to disclose to a third party. "
    "See the Data Handling Statement.",
]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Node:
    def __init__(self, tag: str, attrs: dict[str, str], parent: "Node | None") -> None:
        self.tag, self.attrs, self.parent, self.chunks = tag, attrs, parent, []

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", "".join(self.chunks)).strip()

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent


class Doc(HTMLParser):
    """Every element with its attributes and text, in document order."""

    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[Node] = []
        self._stack: list[Node] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, self._stack[-1] if self._stack else None)
        self.nodes.append(node)
        if tag not in VOID:
            self._stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i].tag == tag:
                del self._stack[i:]
                return

    def handle_data(self, data):
        for node in self._stack:
            node.chunks.append(data)

    def find(self, tag: str | None = None, **attrs) -> list[Node]:
        return [n for n in self.nodes if (tag is None or n.tag == tag) and all(n.attrs.get(k.rstrip("_").replace("_", "-")) == v for k, v in attrs.items())]

    def ids(self) -> dict[str, Node]:
        return {n.attrs["id"]: n for n in self.nodes if "id" in n.attrs}


@pytest.fixture(scope="module")
def html() -> str:
    return (WEB / "intake.html").read_text()


@pytest.fixture(scope="module")
def doc(html) -> Doc:
    return Doc(html)


@pytest.fixture(scope="module")
def index_doc() -> Doc:
    return Doc((WEB / "index.html").read_text())


def js(name: str) -> str:
    return (WEB / "js" / name).read_text()


def code_only(text: str) -> str:
    """The script without its comments (a comment may name an API that the code does not use)."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|\s)//[^\n]*", r"\1", text)


def strip_css(css: str) -> str:
    return STATIC.CSS_COMMENT.sub("", css)


def call(node, tmp_path, *calls):
    spec = tmp_path / "task.json"
    spec.write_text(json.dumps({"kind": "call", "calls": list(calls)}))
    proc = subprocess.run([node, str(CHECK), str(spec)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


# ------------------------------------------------------------------ no remote resources, no network or storage API beyond the allowed few
def test_intake_page_loads_nothing_from_other_hosts(doc):
    page = STATIC.parse(WEB / "intake.html")
    assert STATIC.remote_resources(page) == []  # the shared check: no stylesheet, script, image, frame or media from another host
    assert page.css == []  # no <style> element and no style attribute
    assert [t for t in page.tags if t in ("iframe", "object", "embed", "form", "img", "video", "audio", "base", "source", "track")] == []
    sheets = [n.attrs["href"] for n in doc.find("link") if n.attrs.get("rel") == "stylesheet"]
    scripts = [n.attrs["src"] for n in doc.find("script")]
    assert sheets == ["css/app.css", "css/intake.css"]
    assert scripts == ["js/engine.js", "js/intake_rules.js", "js/intake.js"]
    for url in sheets + scripts:
        assert not STATIC.is_remote(url) and "://" not in url and (WEB / url).is_file(), url
    assert [n for n in doc.find("script") if "src" not in n.attrs or n.text] == []  # no inline script
    icons = [n.attrs["href"] for n in doc.find("link") if n.attrs.get("rel") == "icon"]
    assert len(icons) == 1 and icons[0].startswith("data:image/svg+xml,")  # the same data-URI favicon as index.html
    (index_icon,) = [n.attrs["href"] for n in Doc((WEB / "index.html").read_text()).find("link") if n.attrs.get("rel") == "icon"]
    assert icons[0] == index_icon
    for n in doc.nodes:
        if n.tag == "a" and "href" in n.attrs:
            assert not n.attrs["href"].lower().startswith(("javascript:", "data:", "blob:")), n.attrs


def test_intake_stylesheet_has_no_url_and_only_token_colours():
    css = strip_css((WEB / "css" / "intake.css").read_text())
    assert STATIC.CSS_URL.search(css) is None and STATIC.CSS_IMPORT.search(css) is None  # the font count that test_web_static checks in app.css is unaffected
    assert re.search(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch|color)\(", css) is None  # no colour literal: tokens only
    tokens = set(re.findall(r"--([a-z0-9-]+)\s*:", strip_css((WEB / "css" / "app.css").read_text().split("/* base */")[0])))
    used = set(re.findall(r"var\(--([a-z0-9-]+)\)", css))
    assert used and used <= tokens, used - tokens
    assert "--" not in re.sub(r"var\(--[a-z0-9-]+\)", "", css)  # nothing redefines or adds a custom property
    for banned in ("box-shadow", "gradient", "animation", "transition", "@keyframes", "text-shadow", "filter:", "opacity"):
        assert banned not in css, banned  # docs/DESIGN.md: no shadows, gradients or animation


def test_intake_scripts_use_no_network_api_but_one_same_origin_fetch():
    for name in ("intake.js", "intake_rules.js"):
        assert STATIC.script_problems(js(name)) == [], name
    page = code_only(js("intake.js"))
    fetched = [m.group(2) for m in STATIC.FETCH_LITERAL.finditer(page)]
    assert fetched == ["data/index.json.gz"]  # the file the analysis page loads
    assert len(re.findall(r"\bfetch\(", page)) == 1  # and it is called with no options: a plain GET
    banned = (
        "localStorage", "indexedDB", "document.cookie", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "postMessage", "navigator.clipboard",
        "eval(", "new Function", "innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "window.open",
        "location.assign", "location.replace", "location.href", ".submit(", "FormData", "http://", "https://",
    )
    for token in banned:
        assert token not in page, token
    assert page.count("window.sessionStorage") == 1  # the one explicit "Save in this browser tab" store
    assert page.count(".setItem(") == 1 and page.count(".removeItem(") == 1
    assert page.count("createObjectURL") == 1 and "new Blob(" in page  # a case file is made in the browser, then handed to the user
    assert page.count("crypto.getRandomValues") == 1  # random case references only


def test_intake_rules_module_is_pure():
    rules = code_only(js("intake_rules.js"))
    banned = (
        "document", "window", "fetch(", "localStorage", "sessionStorage", "Date.now", "new Date", "Math.random", "crypto", "setTimeout",
        "XMLHttpRequest", "navigator", "alert(",
    )
    for token in banned:
        assert token not in rules, token


def test_attestations_are_never_prefilled_stored_or_loaded(html, doc):
    group = [n for n in doc.nodes if n.tag == "input" and "data-attest" in n.attrs]
    assert [n.attrs["id"] for n in group] == ["f-attest-1", "f-attest-2", "f-attest-3"]
    assert all(n.attrs.get("type") == "checkbox" and "checked" not in n.attrs for n in group)
    page = code_only(js("intake.js"))
    assert re.search(r"checked\s*[:=]\s*true", page) is None
    for rhs in re.findall(r"S\.attest(?:\[[^\]]*\])?\s*=\s*([^;]+);", page):
        assert rhs.strip() in ("[false, false, false]", "t.checked"), rhs  # reset on every load, or the person's own click
    assert page.count("data-attest") == 3  # the reset, the click handler and nothing else
    schema = json.loads((WEB / "data" / "case_intake.schema.json").read_text())
    assert not [k for k in json.dumps(schema["properties"]).lower().split('"') if "attest" in k or "consent" in k]
    for name in ("golden_complete", "golden_incomplete", "golden_hold"):
        assert "attest" not in (ROOT / "tests" / "fixtures" / "intake" / f"{name}.synthetic.json").read_text().lower()


def test_content_security_policy_forbids_everything_but_same_origin(doc):
    (meta,) = [n for n in doc.find("meta") if n.attrs.get("http-equiv") == "Content-Security-Policy"]
    policy = dict((p.strip().split(" ", 1) + [""])[:2] for p in meta.attrs["content"].split(";") if p.strip())
    assert policy == {"default-src": "'none'", "script-src": "'self'", "style-src": "'self'", "font-src": "'self'", "img-src": "data:", "connect-src": "'self'",
                      "base-uri": "'none'", "form-action": "'none'"}


def test_every_script_syntax_is_valid(node):
    for name in ("intake.js", "intake_rules.js"):
        run = subprocess.run([node, "--check", str(WEB / "js" / name)], capture_output=True, text=True)
        assert run.returncode == 0, run.stderr


# ------------------------------------------------------------------ same chrome as the analysis page
def test_chrome_matches_the_analysis_page(doc, index_doc):
    mine, theirs = doc.find("html")[0], index_doc.find("html")[0]
    assert mine.attrs["lang"] == theirs.attrs["lang"] == "en"
    assert [n.attrs["content"] for n in doc.find("meta") if n.attrs.get("name") == "color-scheme"] == ["light"]
    assert doc.find("meta", name="viewport")[0].attrs["content"] == index_doc.find("meta", name="viewport")[0].attrs["content"]
    skip = doc.find("a", class_="skip")
    assert len(skip) == 1 and skip[0].attrs["href"] == "#main" and skip[0].text == "Skip to content"
    assert doc.nodes.index(skip[0]) < doc.nodes.index(doc.find("header")[0])
    (main,) = doc.find("main")
    assert main.attrs == {"id": "main", "tabindex": "-1"}
    nav = [n for n in doc.find("nav") if n.attrs.get("aria-label") == "Main"]
    assert len(nav) == 1 and nav[0].attrs["class"] == "nav"
    links = [(a.attrs["href"], a.text) for a in doc.nodes if a.tag == "a" and nav[0] in list(a.ancestors())]
    assert links == [
        ("index.html#analyze", "Analyze"), ("intake.html", "Case intake"), ("index.html#method", "Method"),
        ("index.html#literature", "Literature"), ("index.html#about", "About"), ("index.html#legal", "Legal"),
    ]
    assert [a.attrs.get("aria-current") for a in doc.nodes if a.tag == "a" and nav[0] in list(a.ancestors())] == [None, "page", None, None, None, None]
    assert doc.find("a", class_="brand")[0].text == "Genoarch"
    footer_mine, footer_theirs = doc.find("footer")[0], index_doc.find("footer")[0]
    assert footer_mine.attrs == footer_theirs.attrs
    ruo = [n for n in doc.nodes if n.attrs.get("class") == "ruo-footer"], [n for n in index_doc.nodes if n.attrs.get("class") == "ruo-footer"]
    assert [n.text for n in ruo[0]] == [n.text for n in ruo[1]] == ["Research use only. Not a medical device. Not for diagnosis."]
    assert len(doc.find("p", id="footer-versions")) == 1

    def footer_links(d, f):
        return [(a.attrs["href"], a.text) for a in d.nodes if a.tag == "a" and f in list(a.ancestors())]

    assert footer_links(doc, footer_mine) == footer_links(index_doc, footer_theirs)
    assert len(footer_links(doc, footer_mine)) == 4  # IMP13 added the accessibility statement


def test_research_use_only_notice_is_the_a9_text_with_the_product_name(doc):
    (section,) = [n for n in doc.find("section") if n.attrs.get("class") == "ruo-notice"]
    heading = [n for n in doc.nodes if n.tag == "h2" and n.parent is section]
    paras = [n for n in doc.nodes if n.tag == "p" and n.parent is section]
    assert len(heading) == 1 and len(paras) == 5
    assert [heading[0].text] + [p.text for p in paras[:4]] == A9_NOTICE  # A9 Appendix A, word for word, with the product name for [PLATFORM]
    assert section.attrs["aria-labelledby"] == heading[0].attrs["id"]
    assert "[" not in " ".join(p.text for p in paras) and "PLATFORM" not in heading[0].text
    extra = paras[4]  # the one added line points at the Legal page and says what the page sends
    assert extra.attrs["class"] == "meta"
    assert extra.text == "What this page does with what you enter: see Privacy on the Legal page. Nothing is sent off your device."
    assert [(a.attrs["href"], a.text) for a in doc.nodes if a.tag == "a" and a.parent is extra] == [("index.html#legal", "Legal page")]
    (form,) = doc.find("div", id="intake-form")
    assert doc.nodes.index(section) < doc.nodes.index(form)  # shown before anything can be entered
    strong = [n.text for n in doc.nodes if n.tag == "strong" and section in list(n.ancestors())]
    assert strong == ["not", "not", "No output should be used to make a decision about any patient."]


# ------------------------------------------------------------------ accessibility, static part
def test_ids_are_unique_and_every_reference_resolves(doc):
    ids = [n.attrs["id"] for n in doc.nodes if "id" in n.attrs]
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})
    known = set(ids)
    for n in doc.nodes:
        for attr in ("aria-describedby", "aria-labelledby", "aria-controls"):
            for ref in n.attrs.get(attr, "").split():
                assert ref in known, (n.tag, n.attrs.get("id"), attr, ref)
        if n.tag == "label" and "for" in n.attrs:
            assert n.attrs["for"] in known, n.attrs["for"]
        if n.tag == "a" and n.attrs.get("href", "").startswith("#"):
            assert n.attrs["href"][1:] in known, n.attrs["href"]


def test_headings_start_at_one_and_never_skip_a_level(doc):
    levels = [int(n.tag[1]) for n in doc.nodes if re.fullmatch(r"h[1-6]", n.tag)]
    assert levels[0] == 1 and levels.count(1) == 1
    assert all(b <= a + 1 for a, b in zip(levels, levels[1:])), levels
    for n in doc.nodes:
        if re.fullmatch(r"h[1-6]", n.tag):
            assert n.text, n.attrs


def test_every_control_has_a_name_and_the_right_attributes(doc):
    ids = doc.ids()
    labels = {n.attrs["for"]: n.text for n in doc.find("label") if "for" in n.attrs}
    controls = [n for n in doc.nodes if n.tag in ("input", "select", "textarea") and n.attrs.get("type") != "hidden"]
    assert len(controls) == 24  # the radio groups (parental consanguinity and the five yes/no/unknown questions) are built by the script
    for n in controls:
        name = labels.get(n.attrs.get("id", "")) or n.attrs.get("aria-label")
        assert name, (n.tag, n.attrs)
        assert "name" not in n.attrs  # no submitted field names (there is no form, and no query string could carry a value)
        assert "autofocus" not in n.attrs and "accesskey" not in n.attrs
        if n.tag == "input" and n.attrs.get("type") in ("text", None):
            assert n.attrs.get("autocomplete") == "off"
    for n in doc.find("input", id="f-case-ref") + doc.find("input", id="f-variants"):
        assert n.attrs["spellcheck"] == "false" and n.attrs["translate"] == "no"
    for n in doc.nodes:
        assert not [a for a in n.attrs if a.startswith("on")], n.attrs  # no inline event handlers
        if "tabindex" in n.attrs:
            assert int(n.attrs["tabindex"]) <= 0
        assert n.attrs.get("target") != "_blank"
    assert all(n.attrs.get("type") == "button" for n in doc.find("button"))
    for fieldset in doc.find("fieldset"):
        first = [c for c in doc.nodes if c.parent is fieldset][0]
        assert first.tag == "legend" and first.text, fieldset.attrs
    for details in doc.find("details"):
        assert [c.tag for c in doc.nodes if c.parent is details][0] == "summary"
    assert not doc.find("form") and not doc.find("img") and not doc.find("table")  # tables are built by the script (checked in the browser test)
    combos = [n for n in controls if n.attrs.get("role") == "combobox"]
    assert [n.attrs["id"] for n in combos] == ["f-present", "f-absent"]
    for n in combos:
        assert n.attrs["aria-autocomplete"] == "list" and n.attrs["aria-expanded"] == "false" and ids[n.attrs["aria-controls"]].attrs["role"] == "listbox"


def test_live_regions_and_dynamic_containers_exist(doc):
    ids = doc.ids()
    for name in ("status", "verdict-announce"):
        assert ids[name].attrs["role"] == "status" and ids[name].attrs["aria-live"] == "polite" and "sr-only" in ids[name].attrs["class"]
    summary = ids["error-summary"].attrs
    assert summary["tabindex"] == "-1" and "hidden" in summary and summary["aria-labelledby"] == "error-summary-title"
    assert summary["role"] == "group"  # aria-labelledby is only allowed on an element that has a role
    assert ids["index-error"].attrs["role"] == "alert" and "hidden" in ids["index-error"].attrs
    assert ids["btn-download"].attrs["aria-disabled"] == "true" and ids["btn-save"].attrs["aria-disabled"] == "true"  # blocked, and still focusable
    assert "disabled" not in ids["btn-download"].attrs and "disabled" not in ids["btn-save"].attrs
    noscript = doc.find("noscript")
    assert len(noscript) == 1 and "JavaScript" in noscript[0].text


def test_fixed_copy_from_the_message_register_is_verbatim(html):
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    assert "A genome or variant list can point to you or your relatives even without a name; removing identifiers cannot fully prevent that. " \
           "This case stays on this device unless you choose otherwise." in text  # SI1-M128
    rules = js("intake_rules.js")
    held = (
        "Analysis is paused because this case's data-use record (step F1) is not marked open. Nothing was run. "
        "Complete or open the record in F1, then submit the intake again.",
        "There is nothing to analyse yet: the case has no phenotype terms and no variants. "
        "Add at least one coded phenotype term or one variant, then submit again.",
        "The intake was rejected because some fields are not allowed or not coded. Only the field paths are listed, not their values. "
        "Replace them with coded choices and submit again.",
    )
    for fixed in held:
        assert re.sub(r'"\s*\+\s*"', "", re.sub(r"\s+", " ", rules)).count(fixed) == 1, fixed[:40]  # SI1-M095, M096, M097
    page = js("intake.js")
    assert 'ATTEST_TEXT = "This needs your attestation in this session."' in page  # SI1-M110
    assert 'NO_EGRESS = "Nothing was sent off your device."' in page  # SI1-M017
    assert "The HPO index could not be loaded. Check the network connection and reload the page." in page  # SI1-M005
    assert '"The HPO index could not be loaded (HTTP " + res.status + ")."' in page  # SI1-M006


# ------------------------------------------------------------------ the page and its script agree
def fid(key: str) -> str:
    return "f-" + re.sub(r"-+$", "", re.sub(r"[^A-Za-z0-9]+", "-", key))


def test_static_controls_carry_the_ids_the_script_derives_from_their_keys(doc, node, tmp_path):
    ids = doc.ids()
    keyed = [n for n in doc.nodes if "data-key" in n.attrs]
    assert len(keyed) >= 25
    keys = [n.attrs["data-key"] for n in keyed]
    out = call(node, tmp_path, *[{"fn": "fieldId", "args": [k]} for k in keys])
    assert len(out) == len(keyed)
    for n, item in zip(keyed, out):
        assert n.attrs["id"] == item["value"] == fid(n.attrs["data-key"]), n.attrs
    for n in keyed:  # every control has a hint-or-message id pair that points back at it
        if n.tag in ("select", "input", "textarea") and "aria-describedby" in n.attrs:
            for ref in n.attrs["aria-describedby"].split():
                assert ref in ids
    enums = call(node, tmp_path, {"get": "ENUMS"})[0]
    for n in doc.nodes:
        if "data-enum" in n.attrs:
            assert n.attrs["data-enum"] in enums, n.attrs
        if "data-radios" in n.attrs:
            assert n.attrs["data-radios"] == "tri"


def test_every_id_the_script_looks_up_exists_in_the_page(doc):
    page = js("intake.js")
    ids = set(doc.ids())
    looked_up = set(re.findall(r'byId\("([^"]+)"\)', page)) | set(re.findall(r'\$\("#([A-Za-z0-9_-]+)"\)', page))
    looked_up |= set(re.findall(r'showMsg\("([^"]+)"', page))
    looked_up |= {i for group in re.findall(r"for \(const id of \[([^\]]+)\]\)", page) for i in re.findall(r'"([^"]+)"', group)}
    assert looked_up - ids == set(), looked_up - ids
    for kind in ("present", "absent"):  # ids the script builds from the list name
        for name in (f"f-{kind}", f"{kind}-results", f"{kind}-list", f"{kind}-empty", f"{kind}-count", f"f-{kind}-paste", f"{kind}-paste-add"):
            assert name in ids, name
    for target in ("tests-list", "prior-variants-list", "f-add-test", "f-add-prior-variant", "h-add-prior-variant"):
        assert target in ids


def test_form_targets_of_the_completeness_rules_and_the_validation_keys_have_a_control(doc, node, tmp_path):
    ids = set(doc.ids())
    texts = call(node, tmp_path, {"get": "RULE_TEXT"})[0]
    assert sorted(texts) == [f"R{i:02d}" for i in range(1, 21)]  # the twenty S19 rules
    alias = {"tests": "prior_tests_status", "prior_variants": "prior_variants_status"}
    dynamic = re.compile(r"^(?:t|pv):[TV]\d{2}:\w+$")
    for rule, entry in texts.items():
        target = entry["target"]
        if target in ("report_year", "genome_build", "coverage", "data_available", "origin"):
            continue  # these are per-test and per-variant fields, built by the script as t:Txx:<field> and pv:Vxx:<field>
        assert fid(target) in ids, (rule, target)
    for key in ("case_ref", "intake_year", "present", "absent", "onset_hpo", "variants", "review_year", "tests", "prior_variants", "attest",
                "add_prior_variant"):
        assert fid(alias.get(key, key)) in ids, key
    assert dynamic.match("t:T01:report_year") and dynamic.match("pv:V01:origin")
    page = js("intake.js")
    for field in ("report_year", "genome_build", "coverage", "data_available", "origin", "assembly", "test_id", "gene", "hgvs_g", "hgvs_c"):
        assert f'"{field}"' in page, field  # each per-test and per-variant target is built by the script


def test_onset_classes_are_the_onset_descendants_in_the_shipped_index(node, tmp_path):
    (onset,) = call(node, tmp_path, {"get": "ONSET_CLASSES"})
    doc = json.loads(gzip.open(WEB / "data" / "index.json.gz").read())
    other = {f"HP:{n:07d}": name for n, name in zip(doc["other"], doc["other_names"])}
    assert len(onset) == 22 and len({i for i, _ in onset}) == 22
    for term_id, name in onset:
        assert other.get(term_id) == name, (term_id, name, other.get(term_id))  # offered as onset classes: they are in the index as non-phenotype terms
    phenotype_ids = {f"HP:{n:07d}" for n in doc["terms"]["hp"]}
    assert not {i for i, _ in onset} & phenotype_ids
    assert "HP:0000118" in phenotype_ids  # the root that validation warns about is a phenotype term
    assert doc["meta"]["ontology_version"] == "2026-09-01"  # the release the onset list was checked against (IMP06 report)


# ------------------------------------------------------------------ the build carries the page
@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("web_intake_build")
    web, out = base / "web", base / "out"
    shutil.copytree(WEB, web)
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_static.py"), "--web", str(web), "--out", str(out)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return out


def test_site_and_space_builds_carry_the_intake_files_and_the_single_file_build_does_not(built):
    files = ("intake.html", "js/intake.js", "js/intake_rules.js", "css/intake.css", "data/case_intake.schema.json")
    for target in ("site", "hf-space"):
        for name in files:
            assert (built / target / name).read_bytes() == (WEB / name).read_bytes(), (target, name)
        assert STATIC.remote_resources(STATIC.parse(built / target / "intake.html")) == []
    single = (built / "genoarch.html").read_text()
    assert "case_intake" not in single and "GenoarchIntake" not in single  # the single-file page embeds index.html only (PATCH_NOTES)
