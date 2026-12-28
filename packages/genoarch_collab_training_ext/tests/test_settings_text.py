"""Labels of defaults, the one settings object and the wording pack (SL08 task 19; R13 brief item 9)."""

import pytest
from genoarch_collab_training_ext import (
    DECISIONS,
    INBOX_LABELS,
    WORDING,
    DefaultLabel,
    ExtSettings,
    accessibility_claim,
    forbidden_hits,
    render,
    render_pack_markdown,
    share_notice,
)


def test_every_decision_has_a_default_assumed_label_and_no_owner_decision():
    settings = ExtSettings()
    for decision_id in DECISIONS:
        label = settings.label(decision_id)
        assert label.status == "DEFAULT_ASSUMED" and label.owner_decided is False
        assert label.line().startswith(f"DEFAULT_ASSUMED {decision_id}:")


def test_the_label_refuses_an_owner_decided_claim():
    with pytest.raises(ValueError):
        DefaultLabel(decision_id="D50", topic="t", value="v", owner_decided=True)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("decision_id", "other"),
    [
        ("D-SL08-2", {"link_sharing": True}),
        ("D-SL08-3", {"digests_enabled": True}),
        ("D-SL08-4", {"single_reader_up_to_members": 3}),
        ("D-SL08-7", {"imported_panels_private_until_terms_read": False}),
        ("D-SL11-1", {"gallery_composition": "A_plus_B"}),
        ("D-SL11-4", {"kind_c_background": "none"}),
        ("D-SL11-7", {"store_pin": "0.1.28"}),
    ],
)
def test_another_value_changes_the_label(decision_id, other):
    assert ExtSettings().value_of(decision_id) != ExtSettings(**other).value_of(decision_id)


@pytest.mark.parametrize(
    "bad",
    [
        {"node_mode": "node"},
        {"gallery_composition": "all"},
        {"kind_c_background": "giab"},
        {"store_pin": "9.9.9"},
        {"overlap_threshold": 0.0},
        {"single_reader_up_to_members": -1},
    ],
)
def test_settings_refuse_values_outside_the_spec_options(bad):
    with pytest.raises(ValueError):
        ExtSettings(**bad)


def test_no_wording_item_holds_a_forbidden_word_and_every_item_names_its_spec_section():
    for item in WORDING.values():
        assert forbidden_hits(item.text) == [], item.item_id
        assert item.spec_ref.startswith(("SL08", "SL11"))
    for label in INBOX_LABELS.values():
        assert forbidden_hits(label) == []


def test_sign_off_and_node_wording_items_wait_for_counsel():
    assert WORDING["signoff.meaning"].unverified and WORDING["node.notice"].unverified
    table = render_pack_markdown()
    assert table.count("DRAFT_PENDING_COUNSEL_REVIEW") == len(WORDING)


def test_render_refuses_a_missing_or_extra_slot():
    with pytest.raises(KeyError):
        render("share.expiry")
    with pytest.raises(KeyError):
        render("share.expiry", share_days=90, extra=1)


def test_share_notice_adds_the_link_sentence_only_when_link_sharing_is_on():
    assert "link share" not in share_notice(ExtSettings()).lower()
    assert "link share" in share_notice(ExtSettings(link_sharing=True)).lower()
    assert "Notes and panels never appear in a share." in share_notice()


def test_accessibility_claim_names_date_tools_scope_and_never_uses_the_banned_word():
    sentence = accessibility_claim(date="2026-12-25", tools=["a tool name"], scope="the static pages")
    assert sentence.startswith("Tested against WCAG 2.2 AA on 2026-12-25 with a tool name.")
    banned = "com" + "pliant"
    for bad in (
        {"date": "25 Dec", "tools": ["x"], "scope": "s"},
        {"date": "2026-12-25", "tools": [], "scope": "s"},
        {"date": "2026-12-25", "tools": ["x"], "scope": " "},
    ):
        with pytest.raises(ValueError):
            accessibility_claim(**bad)
    with pytest.raises(ValueError):
        accessibility_claim(date="2026-12-25", tools=["x"], scope=f"fully {banned}")
    assert banned not in " ".join(i.text for i in WORDING.values()).lower()


def test_forbidden_hits_finds_constructed_positives_and_allows_the_notice():
    from genoarch_collab_training_ext import _base

    words = [
        "dia" + "gnosis",
        "tre" + "atment",
        "do" + "se",
        "pat" + "ient-ready",
        "clin" + "ical result",
        "sa" + "fe",
        "cu" + "re",
        "pathogenic " + "call for " + "care",
    ]
    for word in words:
        assert forbidden_hits(f"this is a {word} here"), word
    assert forbidden_hits(_base.RUO_NOTICE) == []
    assert forbidden_hits("A note beside the evidence.") == []


def test_forbidden_hits_sees_through_zero_width_characters_and_full_width_letters():
    hidden = "dia" + "\u200b" + "gnosis"
    wide = "".join(chr(ord(c) + 0xFEE0) for c in "cu" + "re")
    assert forbidden_hits(f"a {hidden} here") and forbidden_hits(f"a {wide} here")
