"""Property tests (hypothesis; skipped at collection when it is not installed): escaping never lets markup through, the hash ignores order and assembly time."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

from genoarch_report import build_report, render_html
from genoarch_report.hashing import sha_obj
from genoarch_report.render import h, md_escape
from hypothesis import given, settings
from hypothesis import strategies as st

from ._helpers import load_input

TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00"), max_size=60)
MARKUP = st.text(alphabet=list("<>&\"'[]()|*_`#!~\\-+ \n.1a"), max_size=40)


class Collect(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.data = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.data.append(data)


@given(st.one_of(TEXT, MARKUP))
def test_markdown_escape_leaves_no_unescaped_special_character_and_no_line_break(text):
    out = md_escape(text)
    assert "\n" not in out
    assert not re.search(r"(?<!\\)[`*_{}\[\]<>|#!~&]", out.replace("\\\\", ""))


@given(st.one_of(TEXT, MARKUP))
def test_html_escape_round_trips_the_text_and_creates_no_tag(text):
    parser = Collect()
    parser.feed(f"<p>{h(text)}</p>")
    parser.close()
    assert parser.tags == ["p"] and "".join(parser.data) == text
    assert html.unescape(h(text)) == text


@given(st.dictionaries(st.text(max_size=5), st.one_of(st.integers(), st.text(max_size=5), st.lists(st.integers(), max_size=3)), max_size=6))
def test_the_object_hash_does_not_depend_on_key_order(mapping):
    reordered = dict(reversed(list(mapping.items())))
    assert sha_obj(mapping) == sha_obj(reordered)


@settings(max_examples=12, deadline=None)
@given(st.permutations(range(8)), st.permutations(range(2)), st.permutations(range(2)), st.permutations(range(4)))
def test_the_content_hash_ignores_the_order_of_the_input_lists(envelope_order, pin_order, signoff_order, check_order):
    raw = load_input()
    reference = build_report(raw).header.content_sha256
    shuffled = load_input()
    shuffled["envelopes"] = [shuffled["envelopes"][i] for i in envelope_order]
    shuffled["pins"] = [shuffled["pins"][i] for i in pin_order]
    shuffled["signoffs"] = [shuffled["signoffs"][i] for i in signoff_order]
    shuffled["hgvs_checks"] = [shuffled["hgvs_checks"][i] for i in check_order]
    assert build_report(shuffled).header.content_sha256 == reference


@settings(max_examples=10, deadline=None)
@given(st.integers(min_value=0, max_value=27), st.integers(min_value=0, max_value=23), st.integers(min_value=0, max_value=59))
def test_the_assembly_time_changes_the_page_but_not_the_content_hash(day_offset, hour, minute):
    raw = load_input()
    base = build_report(raw)
    raw["assembled_at"] = f"2026-12-{23 + (day_offset % 8):02d}T{hour:02d}:{minute:02d}:00Z"
    later = build_report(raw)
    assert later.header.content_sha256 == base.header.content_sha256
    assert (render_html(later) == render_html(base)) == (later.header.assembled_at == base.header.assembled_at)
