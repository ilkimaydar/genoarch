"""F13: an opt-in permalink holds the phenotype list in the URL fragment.

UX01 F13: terms were lost on reload and when an HPO link was followed in the same tab; the address held only the route. Now the user can ask for a
link. It holds the identifiers and the Present or Absent mark of every phenotype in the part after "#analyze?" (format v=1&present=...&absent=...) and
nothing else. A browser does not send the fragment to a server, and the page says so and says that the browser history keeps it. Opening a link, at first
load or by pasting it into the address bar of the open page, restores the list; a link that cannot be read is refused with a message, never half loaded.
Nothing is made, copied or written into the address bar until the user presses the button.

Inputs are SYNTHETIC: the mini fixture of tests/fixtures/mini (HP:0001166 Arachnodactyly, HP:0001083 Ectopia lentis with the alternate id HP:0009999,
HP:0001250 Seizure, HP:0000545 Myopia, HP:0001249 Intellectual disability; HP:0000006 is an inheritance term, no phenotype). DOM tests need jsdom
(see tests/js/conftest.py).
"""
from __future__ import annotations

from urllib.parse import urlsplit

import pytest

ARACH, ECTOPIA, SEIZURE, MYOPIA, ID = "HP:0001166", "HP:0001083", "HP:0001250", "HP:0000545", "HP:0001249"
LINK = f"v=1&present={ARACH},{ECTOPIA}&absent={SEIZURE}"
# the list of the Marfan-like example set (the page opens with an empty list; the example is one button away)
EXAMPLE_PAYLOAD = "v=1&present=HP:0001166,HP:0001083,HP:0002616,HP:0001519,HP:0000545"


def pairs(read):
    return [(t["id"], t["status"]) for t in read["terms"]]


# ------------------------------------------------------------------ the payload and the reader (pure)
def test_the_payload_holds_identifiers_and_marks_and_nothing_else(pure):
    terms = [{"id": ECTOPIA, "name": "Ectopia lentis", "status": "present", "input_id": "HP:0009999"},
             {"id": ARACH, "name": "Arachnodactyly", "status": "present"},
             {"id": SEIZURE, "name": "Seizure", "status": "absent"}]
    made = pure("permalink", make=[{"name": "mixed", "terms": terms}, {"name": "present only", "terms": terms[:2]}])["make"]
    assert made["mixed"] == "v=1&present=HP:0009999,HP:0001166&absent=HP:0001250"  # the identifier that was entered is kept, as in the export
    assert made["present only"] == "v=1&present=HP:0009999,HP:0001166"  # no empty absent part
    for payload in made.values():
        assert "Arachnodactyly" not in payload and "name" not in payload and "mode" not in payload and "beta" not in payload  # no names, settings or results


def test_reading_a_link_restores_the_terms_and_their_marks(pure):
    r = pure("permalink", read=[{"name": "ok", "payload": LINK}])["read"]["ok"]
    assert r["ok"] is True and pairs(r) == [(ARACH, "present"), (ECTOPIA, "present"), (SEIZURE, "absent")]
    assert r["message"] == "Restored 3 phenotypes from the link (2 present, 1 absent)."
    assert r["skipped"] == [] and r["notes"] == []


@pytest.mark.parametrize("payload", ["v=1&present=hp_0001166", "v=1&present=HP%3A0001166", "v=1&present=%20HP:0001166%20",
                                     "v=1&present=HP:1166", "v=1&present=HP:0001166,,"])
def test_the_identifier_forms_a_link_may_hold_are_read(pure, payload):
    r = pure("permalink", read=[{"name": "x", "payload": payload}])["read"]["x"]
    assert r["ok"] is True and pairs(r) == [(ARACH, "present")]


def test_an_alternate_identifier_is_resolved_and_the_entered_one_is_kept(pure):
    r = pure("permalink", read=[{"name": "alt", "payload": "v=1&present=HP:0009999"}])["read"]["alt"]
    assert pairs(r) == [(ECTOPIA, "present")] and r["terms"][0]["input_id"] == "HP:0009999"


@pytest.mark.parametrize("name, payload, fragment", [
    ("no version", f"present={ARACH}", "no version number"),
    ("empty", "", "no version number"),
    ("another version", f"v=2&present={ARACH}", "version 2 and this page reads version 1"),
    ("a word as version", f"v=one&present={ARACH}", "version one"),
    ("version twice", f"v=1&v=1&present={ARACH}", "more than once"),
    ("broken escape", "v=1&present=%E0%A4%A", "broken % escape"),
    ("no usable phenotype", "v=1&present=banana,HP:9999999", "holds no phenotype this page can use"),
    ("version only", "v=1", "holds no phenotype this page can use"),
])
def test_a_link_that_cannot_be_read_is_refused_with_a_message_and_loads_nothing(pure, name, payload, fragment):
    r = pure("permalink", read=[{"name": name, "payload": payload}])["read"][name]
    assert r["ok"] is False and fragment in r["message"] and r["message"].startswith("The link was not read")
    assert r["terms"] == []


def test_the_limit_is_300_phenotypes(pure):
    at_limit = "v=1&present=" + ",".join([ARACH] * 300)
    over = "v=1&present=" + ",".join([ARACH] * 301)
    out = pure("permalink", read=[{"name": "at", "payload": at_limit}, {"name": "over", "payload": over}])["read"]
    assert out["at"]["ok"] is True and pairs(out["at"]) == [(ARACH, "present")] and out["at"]["counts"]["repeated"] == 299
    assert out["at"]["message"].count("299 repeated entries counted once") == 1
    assert out["over"]["ok"] is False and "lists 301 phenotypes and this page reads at most 300" in out["over"]["message"]


def test_entries_that_are_not_terms_of_this_index_are_skipped_and_named(pure):
    payload = f"v=1&present={ARACH},HP:9999999,HP:0000006,HP:0000001,banana,HP:12345678"
    r = pure("permalink", read=[{"name": "mixed", "payload": payload}])["read"]["mixed"]
    assert r["ok"] is True and pairs(r) == [(ARACH, "present")]
    by = {x["token"]: x["reason"] for x in r["skipped"]}
    assert by["HP:9999999"].startswith("not in this index")
    assert by["HP:0000006"].startswith("not a phenotype term (Autosomal dominant inheritance)")
    assert by["HP:0000001"].startswith("not a phenotype term")
    assert by["banana"] == "not a valid HPO identifier" and by["HP:12345678"] == "not a valid HPO identifier"
    assert "Skipped 5 entries" in r["message"] and "HP:9999999 (not in this index" in r["message"]


def test_a_term_listed_as_present_and_as_absent_is_read_as_absent_and_the_note_says_so(pure):
    r = pure("permalink", read=[{"name": "both", "payload": f"v=1&present={SEIZURE}&absent={SEIZURE}"}])["read"]["both"]
    assert pairs(r) == [(SEIZURE, "absent")] and r["notes"] == [f"{SEIZURE} is listed as present and as absent; it was read as absent."]
    assert r["counts"]["repeated"] == 1 and r["notes"][0] in r["message"]


def test_a_part_the_page_does_not_read_is_named_and_the_rest_is_loaded(pure):
    r = pure("permalink", read=[{"name": "extra", "payload": f"v=1&present={ARACH}&theme=dark&theme=light&x=1"}])["read"]["extra"]
    assert r["ok"] is True and pairs(r) == [(ARACH, "present")]
    assert r["notes"] == ["The link has a part this page does not read (theme).", "The link has a part this page does not read (x)."]


def test_a_hostile_entry_is_clipped_and_stays_text(pure):
    payload = "v=1&present=" + "<img src=x onerror=alert(1)>" * 5 + f",{ARACH}"
    r = pure("permalink", read=[{"name": "h", "payload": payload}])["read"]["h"]
    assert pairs(r) == [(ARACH, "present")] and all(len(x["token"]) <= 40 for x in r["skipped"])


def test_every_list_survives_its_own_link(pure):
    out = pure("permalink", roundtrip={"seed": 20261223, "lists": 300, "size": 14})["roundtrip"]
    assert out["checked"] == 300 and out["failures"] == []


def test_the_real_index_reads_a_link_of_real_identifiers(pure):
    out = pure("permalink", real=True, read=[{"name": "real", "payload": "v=1&present=HP:0001166,HP:0001083&absent=HP:0001250,HP:0000118"}])["read"]["real"]
    assert out["ok"] is True and len(out["terms"]) == 4 and out["skipped"] == []


# ------------------------------------------------------------------ the page (DOM)
def flow(dom, **spec):
    out = dom("permalink_flow", **spec)
    assert out["page_errors"] == []
    return out


def test_opening_a_link_restores_the_terms_and_the_marks_and_analyses_them(dom):
    out = flow(dom, hash=f"#analyze?{LINK}")
    boot = out["boot"]
    assert [(t["id"], t["status"]) for t in boot["terms"]] == [(ARACH, "present"), (ECTOPIA, "present"), (SEIZURE, "absent")]
    assert boot["input_status"] == "Restored 3 phenotypes from the link (2 present, 1 absent)."
    assert boot["results_hidden"] is False and boot["summary"]["Phenotypes"].startswith("2 present, 1 absent.")  # the ranking was asked for these terms
    assert boot["views"] == ["analyze"] and boot["nav_current"] == ["analyze"]
    assert boot["hash"] == f"#analyze?{LINK}"  # the address is left as the user had it


def test_a_link_holds_what_it_should_after_a_round_trip_through_the_page(dom):
    first = flow(dom, hash=f"#analyze?{LINK}", steps=[{"name": "make", "click": "#make-link"}])
    url = first["steps"][0]["url"]
    assert urlsplit(url).fragment == f"analyze?{LINK}"
    second = flow(dom, hash="#" + urlsplit(url).fragment)
    assert second["boot"]["terms"] == first["boot"]["terms"]  # names, identifiers and marks


def test_no_link_is_made_or_written_unless_the_user_asks(dom):
    out = flow(dom, steps=[{"name": "add", "add": f"{SEIZURE} {ID}"}, {"name": "idle", "wait": 400}])
    for view in [out["boot"]] + out["steps"]:
        assert view["hash"] == "" and view["box_hidden"] is True and view["url"] == "" and view["clipboard"] == []
        assert "#analyze?" not in view["href"]
    assert any(t["id"] == SEIZURE for t in out["steps"][0]["terms"])  # the list did change; the address did not


def test_the_button_makes_the_link_shows_it_selected_and_leaves_address_and_clipboard_alone(dom):
    out = flow(dom, steps=[{"name": "make", "click": "#make-link"}])
    boot, made = out["boot"], out["steps"][0]
    base = boot["href"].split("#")[0]
    assert made["box_hidden"] is False and made["url"] == f"{base}#analyze?{EXAMPLE_PAYLOAD}"
    assert made["focus"] == "permalink-url" and made["selected"] is True
    assert made["hash"] == "" and made["clipboard"] == []  # not written to the address bar, not copied for the user
    said = made["input_status"]
    assert said.startswith("Link made for 5 phenotypes (5 present, 0 absent).") and "was not copied" in said and "address bar was not changed" in said


def test_the_copy_button_copies_the_link_and_says_so(dom):
    out = flow(dom, hash=f"#analyze?{LINK}", steps=[{"name": "make", "click": "#make-link"}, {"name": "copy", "click": "#copy-link"}])
    made, copied = out["steps"]
    assert copied["clipboard"] == [made["url"]] and copied["input_status"] == "Copied the link to the clipboard."


def test_a_link_on_screen_is_hidden_as_soon_as_the_list_changes(dom):
    out = flow(dom, steps=[{"name": "make", "click": "#make-link"}, {"name": "change", "add": f"{SEIZURE} {ID}"}])
    made, changed = out["steps"]
    assert made["box_hidden"] is False and changed["box_hidden"] is True  # a link for the old list is never shown as if it were this list


def test_there_is_nothing_to_link_when_no_phenotype_is_present(dom):
    out = flow(dom, hash=f"#analyze?v=1&absent={SEIZURE}", steps=[{"name": "make", "click": "#make-link"}])
    assert out["steps"][0]["box_hidden"] is True
    assert out["steps"][0]["input_status"] == "There is no phenotype to put in a link. Add at least one present phenotype first."


def test_a_link_that_cannot_be_read_at_first_load_leaves_the_list_empty_and_says_why(dom):
    # F05: the page no longer puts the example list in its place, so nothing on the screen can be taken for the visitor's own patient
    out = flow(dom, hash="#analyze?v=9&present=HP:0001166")
    boot = out["boot"]
    assert boot["input_status"] == "The link was not read: it is of version 9 and this page reads version 1. The list is empty."
    assert boot["terms"] == [] and boot["results_hidden"] is True


def test_a_link_pasted_into_the_open_page_replaces_the_list_and_a_bad_one_leaves_it(dom):
    out = flow(dom, steps=[{"name": "good", "hash": f"#analyze?{LINK}", "analysis": True}, {"name": "bad", "hash": "#analyze?v=2&present=HP:0001166"}])
    good, bad = out["steps"]
    assert [(t["id"], t["status"]) for t in good["terms"]] == [(ARACH, "present"), (ECTOPIA, "present"), (SEIZURE, "absent")]
    assert good["input_status"] == "Restored 3 phenotypes from the link (2 present, 1 absent)."
    assert good["summary"]["Phenotypes"].startswith("2 present, 1 absent.")
    assert bad["terms"] == good["terms"] and bad["input_status"].endswith("Your list was left as it is.") and "version 2" in bad["input_status"]


def test_a_route_without_a_link_does_not_touch_the_list(dom):
    out = flow(dom, hash=f"#analyze?{LINK}", steps=[{"name": "method", "hash": "#method"}, {"name": "back", "hash": "#analyze"}])
    boot, method, back = out["boot"], out["steps"][0], out["steps"][1]
    assert method["views"] == ["method"] and back["views"] == ["analyze"] and back["terms"] == boot["terms"]


def test_the_page_says_that_nothing_is_sent_and_the_controls_work_by_keyboard(dom):
    out = flow(dom)
    a = out["attrs"]
    assert a["make"] == {"tag": "BUTTON", "type": "button", "describedby": "link-note", "tabindex": None}
    assert a["copy"]["tag"] == "BUTTON" and a["copy"]["tabindex"] is None
    assert a["field"] == {"tag": "INPUT", "readonly": True, "label": "Link to this phenotype list", "tabindex": None}
    assert a["status_role"] == "status" and a["status_live"] == "polite" and a["note_in_dom_order_after_button"] is True
    for fragment in ("part of the address after #", "does not send that part to a server", "not sent anywhere", "browser history keeps it",
                     "No link is made unless you press the button", "open in a new tab"):
        assert fragment in a["note"], fragment


def test_links_from_a_term_to_the_hpo_site_open_in_a_new_tab_so_the_list_stays(dom):
    links = flow(dom)["attrs"]["hpo_links"]
    assert links and all(x["target"] == "_blank" and set(x["rel"].split()) >= {"noopener", "noreferrer"} for x in links)


def test_a_link_never_causes_a_request(dom):
    out = flow(dom, hash=f"#analyze?{LINK}", steps=[{"name": "make", "click": "#make-link"}])
    assert out["requests"] and all(r.startswith("data/") or r == "health" for r in out["requests"])
    assert not any("HP:" in r or "present=" in r for r in out["requests"])  # the list is in no request the page made
