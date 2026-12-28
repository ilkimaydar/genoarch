"""Colour contrast of the case intake page, measured from the stylesheets (WCAG 2.2 AA: 1.4.3 text 4.5:1, 1.4.11 controls and focus 3:1).

web/css/intake.css builds only on the colour tokens of web/css/app.css, so the whole palette is a handful of pairs and every pair can be computed
here, with the WCAG relative-luminance formula, without a browser. tests/browser/test_intake_browser.py repeats the check on the rendered page
(opt-in, needs a browser). Nothing here touches the network.
"""
from __future__ import annotations

import re
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CSS_DIR = ROOT / "web" / "css"
SURFACES = ("bg", "surface", "accent-tint", "warn-tint")  # every background a piece of text or a border can sit on
TEXT_TOKENS = ("ink", "ink-2", "warn", "accent")  # text colours intake.css may use on any surface; ink-3 is for borders only
BORDER_TOKENS = ("ink", "ink-3", "accent", "warn")  # borders that mark a control or carry a meaning; --rule and --rule-strong are for plain dividers
COLOUR_PROPS = ("color", "background", "background-color", "accent-color", "caret-color", "fill", "stroke", "text-decoration-color")


# ------------------------------------------------------------------ a small CSS reader (the stylesheets are plain rules and @media blocks)
def strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def declarations(body: str) -> dict[str, str]:
    parts, depth, cur = [], 0, ""
    for ch in body:
        depth += (ch == "(") - (ch == ")")
        if ch == ";" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    out = {}
    for part in parts:
        if ":" in part:
            key, value = part.split(":", 1)
            out[key.strip().lower()] = value.strip()
    return out


def rules(css: str, media: str = "") -> list[tuple[str, list[str], dict[str, str]]]:
    """(media query, selectors, declarations) of every style rule, @media blocks flattened, other at-rules skipped."""
    css, found, i = strip_comments(css), [], 0
    while True:
        j = css.find("{", i)
        if j < 0:
            return found
        head, depth, k = css[i:j].strip(), 1, j + 1
        while depth:
            depth += (css[k] == "{") - (css[k] == "}")
            k += 1
        body = css[j + 1:k - 1]
        if head.startswith("@media"):
            found += rules(body, head)
        elif not head.startswith("@"):
            found.append((media, [s.strip() for s in head.split(",")], declarations(body)))
        i = k


def read_rules(name: str):
    return rules((CSS_DIR / name).read_text())


def var_names(value: str) -> list[str]:
    return re.findall(r"var\(--([a-z0-9-]+)\)", value)


APP_CSS = (CSS_DIR / "app.css").read_text()
TOKENS = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", re.search(r":root\s*\{(.*?)\n\}", APP_CSS, re.S).group(1)))


def luminance(token: str) -> float:
    def lin(c: int) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(TOKENS[token][i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


INTAKE = read_rules("intake.css")
APP = read_rules("app.css")


# ------------------------------------------------------------------ the tokens and the ratios documented next to them
def test_the_documented_ratios_are_the_measured_ones():
    documented = {("ink", "bg"): 17.99, ("ink-2", "bg"): 8.04, ("ink-2", "surface"): 7.49, ("ink-2", "accent-tint"): 6.88,
                  ("ink-3", "bg"): 5.81, ("ink-3", "surface"): 5.41, ("ink-3", "accent-tint"): 4.97,  # --ink-3 darkened by IMP13 (F28)
                  ("accent", "bg"): 8.66, ("accent", "accent-tint"): 7.42, ("warn", "warn-tint"): 6.09}
    note = APP_CSS[APP_CSS.index(":root"):APP_CSS.index("--bg:")]  # the comment above the tokens
    assert set(TOKENS) >= {"bg", "surface", "ink", "ink-2", "ink-3", "rule", "rule-strong", "accent", "accent-tint", "warn", "warn-tint"}
    for (a, b), value in documented.items():
        assert round(ratio(a, b), 2) == value, (a, b, ratio(a, b))
        assert f"{value:.2f}" in note, (a, b, value)  # the comment says what the arithmetic says


def test_every_colour_in_the_intake_stylesheet_is_a_defined_token():
    words = {"none", "solid", "dashed", "dotted", "double", "inherit", "0"}
    seen = set()
    for _, selectors, decl in INTAKE:
        for prop, value in decl.items():
            if prop in COLOUR_PROPS or prop.startswith(("border", "outline")):
                rest = re.sub(r"var\(--[a-z0-9-]+\)|\b\d+(?:\.\d+)?px\b", " ", value).split()
                assert set(rest) <= words, (selectors[0], prop, value)  # no hex, rgb(), named colour or other literal
                for name in var_names(value):
                    assert name in TOKENS, (selectors[0], prop, name)
                    seen.add(name)
    assert seen <= set(TOKENS) and {"ink", "accent", "warn", "bg"} <= seen


# ------------------------------------------------------------------ text, 1.4.3
def test_text_colours_in_the_intake_stylesheet_are_readable_on_every_surface():
    used = set()
    for _, selectors, decl in INTAKE:
        if "color" not in decl:
            continue
        (token,) = var_names(decl["color"]) or [None]
        assert token is not None and token != "ink-3", (selectors[0], decl["color"])  # ink-3 is 4.97:1 on the tinted panels (IMP13 F28); borders only here
        used.add(token)
        background = (var_names(decl.get("background", "")) or var_names(decl.get("background-color", "")) or [None])[0]
        if token == "bg":  # light text only on the two dark fills
            assert background in ("accent", "ink"), (selectors[0], background)
        if background is not None:
            assert ratio(token, background) >= 4.5, (selectors[0], token, background, ratio(token, background))
    assert used <= set(TEXT_TOKENS) | {"bg"}
    for token, surface in product(TEXT_TOKENS, SURFACES):
        assert ratio(token, surface) >= 4.5, (token, surface, ratio(token, surface))  # so a colour-only rule is safe wherever the element sits


def test_every_text_and_background_pair_the_shared_stylesheet_names_together_is_readable():
    pairs = 0
    for _, selectors, decl in APP:
        fg = (var_names(decl.get("color", "")) or [None])[0]
        bg = (var_names(decl.get("background", "")) or var_names(decl.get("background-color", "")) or [None])[0]
        if fg and bg:
            pairs += 1
            assert ratio(fg, bg) >= 4.5, (selectors[0], fg, bg, ratio(fg, bg))
    assert pairs >= 10  # the rules the intake page inherits: body, links, .btn, .grid th, .status.error and the rest


# ------------------------------------------------------------------ controls, focus and meaning-bearing borders, 1.4.11
CONTROL = re.compile(r"\binput\b|\bselect\b|\btextarea\b|\.btn\b|file-selector-button")


def border_tokens(decl: dict[str, str], *props: str) -> list[str]:
    return [name for prop, value in decl.items() if prop in props or (not props and prop.startswith("border")) for name in var_names(value)]


def test_borders_of_controls_reach_3_to_1_on_every_surface():
    controls = 0
    for _, selectors, decl in INTAKE:
        if not any(CONTROL.search(s) for s in selectors):
            continue
        for token in border_tokens(decl):
            controls += 1
            assert token in BORDER_TOKENS, (selectors[0], token)  # not --rule or --rule-strong, which are 1.37 to 1.88:1
            for surface in SURFACES:
                assert ratio(token, surface) >= 3.0, (selectors[0], token, surface, ratio(token, surface))
    assert controls >= 6


def test_borders_that_carry_a_meaning_reach_3_to_1_and_differ_by_pattern_not_only_by_colour():
    def decl_of(selector: str) -> dict[str, str]:
        (found,) = [d for _, sels, d in INTAKE if selector in sels]
        return found

    emphasis = {".verdict": "border-left", ".verdict.is-ready-with-limits": "border-left", ".verdict.is-hold": "border-left",
                ".t-group.is-blocking .t-item": "border-left", ".t-group.is-limiting .t-item": "border-left", ".t-group.is-advisory .t-item": "border-left",
                ".ruo-notice": "border-left", ".error-summary": "border", ".confirm-box": "border", ".synthetic-note": "border",
                'input[aria-invalid="true"]': "border"}
    for selector, prop in emphasis.items():
        for token in border_tokens(decl_of(selector), prop):
            assert token in BORDER_TOKENS, (selector, token)
            for surface in SURFACES:
                assert ratio(token, surface) >= 3.0, (selector, token, surface)

    def pattern(selector: str, *props: str) -> list[str]:  # width and style with the colour taken out
        merged: dict[str, str] = {}
        for sel in (".verdict", selector):
            merged.update({k: v for k, v in decl_of(sel).items() if k in props})
        return [re.sub(r"var\(--[a-z0-9-]+\)", "C", merged[k]) for k in props if k in merged]

    verdicts = {name: pattern(sel, "border", "border-left") for name, sel in
                (("ready", ".verdict"), ("limits", ".verdict.is-ready-with-limits"), ("hold", ".verdict.is-hold"))}
    assert verdicts["ready"] == ["1px solid C", "6px solid C"]
    assert verdicts["limits"] == ["1px solid C", "8px double C"]
    assert verdicts["hold"] == ["2px solid C", "8px solid C"]
    assert len({tuple(v) for v in verdicts.values()}) == 3  # three verdicts, three shapes: the word is the meaning, the shape is a second cue
    severity = {name: re.sub(r"var\(--[a-z0-9-]+\)", "C", decl_of(f".t-group.is-{name} .t-item")["border-left"])
                for name in ("blocking", "limiting", "advisory")}
    assert severity == {"blocking": "4px solid C", "limiting": "4px double C", "advisory": "4px dotted C"}


def test_the_focus_ring_is_the_accent_colour_and_is_never_removed():
    ring = [(sels, d) for _, sels, d in APP if ":focus-visible" in sels]
    assert len(ring) == 1 and ring[0][1]["outline"] == "2px solid var(--accent)" and ring[0][1]["outline-offset"] == "2px"
    for surface in SURFACES:
        assert ratio("accent", surface) >= 3.0, surface
    focus = [(sels, d) for _, sels, d in INTAKE if any(":focus" in s for s in sels)]
    assert len(focus) == 1
    assert {"input:focus", "select:focus", "textarea:focus"} <= set(focus[0][0]) and focus[0][1]["outline"] == "2px solid var(--accent)"
    for _, selectors, decl in INTAKE:
        for prop in ("outline", "outline-style", "outline-width"):
            assert decl.get(prop, "x") not in ("none", "0"), (selectors[0], prop)  # no rule takes the ring away
    for _, selectors, decl in APP:  # in the shared sheet only the programmatic focus target of the page body has none
        if decl.get("outline") in ("none", "0"):
            # IMP13: programmatic focus targets (results block, the literature skip target) and a mouse-focused radio label; the keyboard ring stays
            allowed = (["main:focus", ".results:focus"], ["#lit-after:focus"], [".seg-opt input:focus:not(:focus-visible) + span"])
            assert selectors in allowed, selectors


# ------------------------------------------------------------------ target size, reflow and motion
def test_touch_targets_are_at_least_44px_on_narrow_screens_and_never_under_24px():
    narrow = {sel: d for media, sels, d in INTAKE if media == "@media (max-width: 860px)" for sel in sels}
    for selector in (".btn", 'input[type="text"]', 'input[type="file"]', ".choice", ".check", ".choice label", ".check label", ".jump a", ".paste summary"):
        assert narrow[selector]["min-height"] == "44px", selector
    assert narrow[".jump a"]["min-width"] == "44px"  # a short link such as "Start" is still a 44 px target
    sizes = [(sels[0], int(m.group(1))) for media, sels, d in INTAKE if not media for m in [re.fullmatch(r"(\d+)px", d.get("min-height", ""))] if m]
    assert sizes and all(px >= 24 for _, px in sizes), sizes
    for media, sels, d in INTAKE:  # a control narrower than 24px or fixed at a width that cannot reflow
        for prop in ("width", "min-width", "height"):
            m = re.fullmatch(r"(\d+)px", d.get(prop, ""))
            if m and CONTROL.search(sels[0]):
                assert int(m.group(1)) >= 18, (sels[0], prop)  # the radio and checkbox boxes are 18px, with a 28px label row around each


def test_layout_is_one_column_below_1101px_and_the_panel_sticks_only_above_it():
    wide = [(sels, d) for media, sels, d in INTAKE if media == "@media (min-width: 1101px)"]
    assert any(".triage" in sels and d.get("position") == "sticky" for sels, d in wide)
    assert not [1 for media, sels, d in INTAKE if not media and d.get("position") in ("sticky", "fixed")]
    base = {s: d for media, sels, d in INTAKE if not media for s in sels}
    assert base[".intake-layout"]["grid-template-columns"] == "minmax(0, 1fr)"  # one column until the media query adds the panel
    assert all("px" not in base[s].get("max-width", "") for s in base), "max-width is in rem so that it scales with the reader's text size"
    small = {s: d for media, sels, d in INTAKE if media == "@media (max-width: 560px)" for s in sels}
    assert small[".card-grid"]["grid-template-columns"] == "minmax(0, 1fr)"


def test_motion_is_off_for_everyone_and_the_shared_override_stays():
    assert "@media (prefers-reduced-motion: reduce)" in APP_CSS and "transition: none !important" in APP_CSS and "animation: none !important" in APP_CSS
    css = strip_comments((CSS_DIR / "intake.css").read_text())
    assert not re.search(r"transition|animation|@keyframes|scroll-behavior", css)
    script = (ROOT / "web" / "js" / "intake.js").read_text()
    assert "smooth" not in script  # scrollIntoView is called with behavior "auto"


@pytest.mark.parametrize("a,b", [("rule", "bg"), ("rule-strong", "bg")])
def test_the_pairs_the_stylesheet_avoids_really_are_below_the_text_limit_or_the_line_limit(a, b):
    # the two rule colours (1.37 and 1.88) as control borders are what the other tests keep out (IMP13 F28 lifted ink-3 above 4.5)
    assert ratio(a, b) < (4.5 if a == "ink-3" else 3.0)
