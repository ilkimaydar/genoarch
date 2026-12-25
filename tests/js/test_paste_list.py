"""F11: after any paste the page says how many phenotypes were added and which entries were skipped and why.

The old handler needed two HPO identifiers; one identifier, one identifier with text, bare numbers and a list of term names added nothing, and a mixed
paste dropped tokens without a word. Now every entry of a paste is read, added or skipped with a reason (GE.planPaste), a single identifier is
accepted, and the result is said in the role=status line under the search box. The text of each message is checked here because it is the
only thing a screen-reader user hears.

Inputs are SYNTHETIC: HPO ids and names of the synthetic mini fixture (tests/fixtures/mini), written for these tests. No patient data.
"""
from __future__ import annotations

import json
import random

import pytest

ARACHNODACTYLY, ECTOPIA, SEIZURE, MYOPIA, AORTA = "HP:0001166", "HP:0001083", "HP:0001250", "HP:0000545", "HP:0002616"
ECTOPIA_OLD = "HP:0009999"  # an alternative id of the mini fixture, replaced by HP:0001083
NOT_PHENOTYPE, UNKNOWN = "HP:0000006", "HP:0099999"


def plans(pure, **texts):
    cases = [{"name": k, "text": v[0] if isinstance(v, tuple) else v, "current": v[1] if isinstance(v, tuple) else []} for k, v in texts.items()]
    return pure("paste_plans", cases=cases)


def plan_of(pure, text, current=None):
    return plans(pure, c=(text, current or []))["c"]


def ids(plan, status=None):
    return [a["id"] for a in plan["add"] if status is None or a["status"] == status]


def accounted(plan) -> int:
    fresh = [a for a in plan["add"] if not a["existing"]]
    return len(fresh) + len(plan["changed"]) + len(plan["already"]) + len(plan["kept"]) + plan["counts"]["repeated"] + len(plan["skipped"])


@pytest.mark.parametrize("text", [
    "HP:0001166", "HP:0001166,", "HP:0001166.", "  HP:0001166\n", "hp:0001166", "HP_0001166", "HPO:0001166", "hpo_0001166", "HP: 0001166", "HP0001166",
    "0001166", '"HP:0001166"', "(HP:0001166)", "[HP:0001166]", "http://purl.obolibrary.org/obo/HP_0001166", "https://hpo.jax.org/browse/term/HP:0001166",
])
def test_a_single_identifier_in_any_common_form_is_accepted(pure, text):
    plan = plan_of(pure, text)
    assert plan["intercept"] is True and plan["kind"] == "list"
    assert ids(plan) == [ARACHNODACTYLY] and plan["skipped"] == []
    assert plan["message"] == "Added 1 phenotype: Arachnodactyly (HP:0001166). The list now has 1 phenotype."


def test_one_identifier_with_its_own_label_or_with_other_text(pure):
    out = plans(pure, tsv="HP:0001166\tArachnodactyly", synonym="HP:0001166 (Long slender fingers)", text="HP:0001166 and then some more words",
                multi="HP:0001166\tArachnodactyly\nHP:0001083 dislocated lens, noted at age 3")
    for name in ("tsv", "synonym", "multi"):  # a label beside the identifier is not an entry
        assert out[name]["skipped"] == [], name
    assert ids(out["tsv"]) == [ARACHNODACTYLY] and ids(out["multi"]) == [ARACHNODACTYLY, ECTOPIA]
    assert ids(out["text"]) == [ARACHNODACTYLY]  # text beside the only identifier of a one-line paste is reported, not dropped
    assert [s["token"] for s in out["text"]["skipped"]] == ["and then some more words"]
    assert out["text"]["skipped"][0]["reason"] == "text that is not an HPO identifier"


def test_a_mixed_paste_adds_what_it_can_and_names_every_skipped_token_with_its_reason(pure):
    """The UX01 probe: a 12-token paste added 6 terms and dropped four tokens without a word."""
    text = f"{ARACHNODACTYLY} {NOT_PHENOTYPE} {UNKNOWN} 0001083 HPO:0001250 1166 OMIM:154700 HP:00012345 {ARACHNODACTYLY}"
    plan = plan_of(pure, text)
    assert ids(plan) == [ARACHNODACTYLY, ECTOPIA, SEIZURE]
    reasons = {s["token"]: s["reason"] for s in plan["skipped"]}
    assert "not a phenotype term (Autosomal dominant inheritance)" in reasons[NOT_PHENOTYPE]
    assert "not in this index" in reasons[UNKNOWN]
    assert "a number without the HP: prefix" in reasons["1166"]
    assert "not an HPO identifier (OMIM" in reasons["OMIM:154700"]
    assert reasons["HP:00012345"] == "not a valid HPO identifier"
    assert plan["counts"] == {"entries": 9, "repeated": 1}  # the repeated identifier is counted once
    assert accounted(plan) == plan["counts"]["entries"]
    msg = plan["message"]
    assert msg.startswith("Read 9 entries. Added 3 phenotypes: Arachnodactyly (HP:0001166); Ectopia lentis (HP:0001083); Seizure (HP:0001250).")
    assert "Skipped 5 entries:" in msg and "1 repeated entry counted once." in msg and msg.endswith("The list now has 3 phenotypes.")
    for token in reasons:
        assert token in msg


def test_one_term_name_per_line_adds_exact_names_and_synonyms_in_any_case(pure):
    text = "Arachnodactyly\n  ectopia LENTIS \n- Myopia.\n2) Seizures\nNearsightedness\nLong slender fingers"
    plan = plan_of(pure, text)
    assert ids(plan) == [ARACHNODACTYLY, ECTOPIA, MYOPIA, SEIZURE]  # Nearsightedness and Long slender fingers repeat Myopia and Arachnodactyly
    assert plan["counts"] == {"entries": 6, "repeated": 2} and plan["skipped"] == []
    by_id = {a["id"]: a for a in plan["add"]}
    assert by_id[SEIZURE]["matched"] == "Seizures" and by_id[ARACHNODACTYLY]["matched"] is None
    assert "Seizure (HP:0001250, from the synonym “Seizures”)" in plan["message"]
    assert accounted(plan) == 6


def test_a_name_that_matches_no_term_is_skipped_and_the_message_says_where_to_look(pure):
    plan = plan_of(pure, "Arachnodactyly\nPatient is tall.\nMyopia\nfoo bar")
    assert ids(plan) == [ARACHNODACTYLY, MYOPIA]
    assert [s["token"] for s in plan["skipped"]] == ["Patient is tall", "foo bar"]  # trailing punctuation is not part of the name
    assert all(s["reason"] == "no term has exactly this name or synonym" for s in plan["skipped"])
    assert "Type a name in the search box to see the terms it matches." in plan["message"]


def test_negation_is_never_added_as_present(pure):
    out = plans(pure, names="no seizures\nwithout myopia\nabsent Arachnodactyly\nArachnodactyly", id_line="HP:0001250 absent", id_before="no HP:0001250",
                two="HP:0001250 HP:0001166 not seen")
    assert ids(out["names"]) == [ARACHNODACTYLY]  # only the line without a negation
    assert [s["token"] for s in out["names"]["skipped"]] == ["no seizures", "without myopia", "absent Arachnodactyly"]
    for name in ("id_line", "id_before", "two"):
        assert out[name]["add"] == [], name
        assert all("does not read negation" in s["reason"] for s in out[name]["skipped"]), name
    assert len(out["two"]["skipped"]) == 2  # a line that says "not" gives no id on it the benefit of the doubt
    assert "press Absent" in out["names"]["message"]


def test_an_alternative_identifier_is_resolved_and_the_old_one_named(pure):
    plan = plan_of(pure, f"{ECTOPIA_OLD} {ARACHNODACTYLY}")
    by_id = {a["id"]: a for a in plan["add"]}
    assert by_id[ECTOPIA]["input_id"] == ECTOPIA_OLD and by_id[ARACHNODACTYLY]["input_id"] is None
    assert "Ectopia lentis (HP:0001083, replaces HP:0009999)" in plan["message"]


def test_terms_already_listed_are_not_added_again_and_keep_their_status(pure):
    current = [[SEIZURE, "absent"], [MYOPIA, "present"]]
    plan = plan_of(pure, f"{SEIZURE} {MYOPIA} {ARACHNODACTYLY}", current)
    assert ids(plan) == [ARACHNODACTYLY] and plan["already"] == [MYOPIA] and plan["changed"] == []
    assert [(k["id"], k["status"]) for k in plan["kept"]] == [(SEIZURE, "absent")]
    assert "1 phenotype was already in the list." in plan["message"] and "Seizure (HP:0001250) stays Absent" in plan["message"]
    assert plan["total"] == 3 and plan["message"].endswith("The list now has 3 phenotypes.")
    nothing = plan_of(pure, f"{MYOPIA}", current)
    assert nothing["add"] == [] and nothing["message"].startswith("No phenotype was added. 1 phenotype was already in the list.")


def test_a_repeated_entry_is_counted_once(pure):
    plan = plan_of(pure, "HP:0001166 HP:0001166 hp_0001166")
    assert ids(plan) == [ARACHNODACTYLY] and plan["counts"] == {"entries": 3, "repeated": 2}
    assert "2 repeated entries counted once." in plan["message"]


@pytest.mark.parametrize("text", ["arachnodactyly", "some words here", "seizures, onset at age 3", "Seizure; foo", "no seizures", "", "   ", "\n\n", "-\n-"])
def test_free_text_with_no_identifier_is_left_to_the_search_box(pure, text):
    assert plan_of(pure, text) == {"intercept": False}


@pytest.mark.parametrize("text", ["Seizure, Myopia", "Seizure; Myopia", "Seizure\tMyopia", "seizures,Myopia,foo"])
def test_names_cut_at_commas_semicolons_or_tabs_are_a_list_when_two_are_exact_names(pure, text):
    plan = plan_of(pure, text)
    assert plan["intercept"] is True and ids(plan) == [SEIZURE, MYOPIA]


def test_text_beside_identifiers_that_is_not_a_label_is_reported(pure):
    plan = plan_of(pure, "HP:0001166 https://example.org/x HP:0001083")
    assert ids(plan) == [ARACHNODACTYLY, ECTOPIA]
    assert [(s["token"], s["reason"]) for s in plan["skipped"]] == [("https://example.org/x", "text that is not an HPO identifier")]
    assert accounted(plan) == plan["counts"]["entries"] == 3


def test_a_number_beside_words_is_part_of_the_text(pure):
    plan = plan_of(pure, "5 episodes\nMyopia\nHP:0001166 noted at age 3")
    assert ids(plan) == [MYOPIA, ARACHNODACTYLY]
    assert [s["token"] for s in plan["skipped"]] == ["5 episodes"]  # "noted at age 3" is the label text of the identifier on its line


def test_a_number_alone_is_reported_not_ignored(pure):
    plan = plan_of(pure, "1166")
    assert plan["intercept"] is True and plan["add"] == []
    assert plan["message"].startswith("No phenotype was added. Skipped 1 entry: 1166 (a number without the HP: prefix")


def test_a_list_of_identifiers_written_as_json_text_is_a_list(pure):
    plan = plan_of(pure, json.dumps([ARACHNODACTYLY, ECTOPIA, "OMIM:154700"]))
    assert ids(plan) == [ARACHNODACTYLY, ECTOPIA] and [s["token"] for s in plan["skipped"]] == ["OMIM:154700"]


def test_a_name_shared_by_two_terms_is_skipped_and_both_are_named(pure):
    """Real index: some synonyms are carried by more than one term. Such a name is never resolved by a guess."""
    shared = pure("ambiguous_labels", real=True, limit=2)
    assert shared, "the committed index has no name or synonym shared by two terms: the check below would test nothing"
    for hit in shared:
        plan = pure("paste_plans", real=True, cases=[{"name": "c", "text": f"{hit['label']}\nArachnodactyly"}])["c"]
        assert [s["token"] for s in plan["skipped"]] == [hit["label"]] or plan["skipped"][0]["token"].startswith(hit["label"][:39])
        assert "it matches" in plan["skipped"][0]["reason"] and "type it in the box to choose one" in plan["skipped"][0]["reason"]
        assert all(i not in ids(plan) for i in hit["ids"])


def test_every_entry_of_a_random_paste_is_accounted_for(pure):
    """Seeded token soup: identifiers in many forms, alternative and unknown ids, names, synonyms, negations, numbers, other identifiers, free text."""
    rng = random.Random(20261223)
    pool = ["HP:0001166", "hp_0001083", "HPO:0001250", "0000545", "HP:0009999", "HP:0000006", "HP:0099999", "HP:00012345", "HP:", "1166", "123456789",
            "OMIM:154700", "Arachnodactyly", "ectopia lentis", "Seizures", "no seizures", "absent myopia", "free text here", "patient", "and", "http://purl.obolibrary.org/obo/HP_0002616",
            "https://example.org/page", "-", "*", "1.", "HP:0001166", "Nearsightedness", "Myopia."]
    seps = [" ", ", ", "; ", "\n", "\t", " | ", "\r\n"]
    cases = []
    for k in range(160):
        text = ""
        for _ in range(rng.randint(1, 9)):
            text += rng.choice(pool) + rng.choice(seps)
        current = [[rng.choice([ARACHNODACTYLY, SEIZURE, AORTA, "HP:0000118"]), rng.choice(["present", "absent"])] for _ in range(rng.randint(0, 3))]
        cases.append({"name": f"c{k}", "text": text, "current": current})
    known = set(pure("term_ids")["ids"])
    out = pure("paste_plans", cases=cases)
    again = pure("paste_plans", cases=cases)
    assert out == again  # deterministic
    seen_list = seen_not = 0
    for c in cases:
        plan = out[c["name"]]
        if not plan["intercept"]:
            seen_not += 1
            continue
        seen_list += 1
        assert accounted(plan) == plan["counts"]["entries"], (c["text"], plan)
        assert all(a["id"] in known for a in plan["add"])
        current = {i for i, _ in c["current"]}
        assert len({a["id"] for a in plan["add"]}) == len(plan["add"])
        fresh = [a for a in plan["add"] if not a["existing"]]
        assert plan["total"] == len(current) + len(fresh) and f"The list now has {plan['total']} phenotype" in plan["message"]
        assert all(a["status"] == "present" for a in plan["add"])  # a list paste only adds present terms
        for s in plan["skipped"][:12]:
            assert s["token"] in plan["message"]
    assert seen_list > 100 and seen_not > 0  # both outcomes occur, so the loop above tested something


# ---------------------------------------------------------------- the page


def test_the_page_adds_a_single_identifier_and_says_so_for_every_kind_of_paste(dom):
    steps = [
        {"name": "single", "text": "HP:0001166", "clear": True, "analysis": True},
        {"name": "again", "text": "HP:0001166"},
        {"name": "blob", "text": "HP:0001083 HP:0000006 1166 hpo:0001250", "analysis": True},
        {"name": "names", "text": "Myopia\nno seizures\nAortic root aneurysm", "analysis": True},
        {"name": "nothing", "text": "OMIM:154700 99999"},
        {"name": "phrase", "text": "ectopia"},
    ]
    out = dom("paste_flow", steps=steps)
    assert out["page_errors"] == [] and out["requests"].count("analyze") == 0
    single, again, blob, names, nothing, phrase = out["steps"]
    assert single["prevented"] is True and [t["id"] for t in single["terms"]] == [ARACHNODACTYLY] and single["result_hidden"] is False
    assert single["status_line"] == "Added 1 phenotype: Arachnodactyly (HP:0001166). The list now has 1 phenotype."
    # nothing new: the line says so and no analysis starts
    assert again["renders"] == 0 and again["status_line"].startswith("No phenotype was added. 1 phenotype was already in the list.")
    # a mixed paste: the skipped tokens are named with their reasons
    assert [t["id"] for t in blob["terms"]] == [ARACHNODACTYLY, ECTOPIA, SEIZURE]
    assert "Skipped 2 entries: HP:0000006 (not a phenotype term (Autosomal dominant inheritance)" in blob["status_line"]
    assert "1166 (a number without the HP: prefix" in blob["status_line"]
    assert names["status_line"].startswith("Read 3 entries. Added 2 phenotypes: Myopia (HP:0000545); Aortic root aneurysm (HP:0002616).")
    assert "Skipped 1 entry: no seizures (it says the finding is absent" in names["status_line"]
    assert "Seizure" in [t["name"] for t in names["terms"]]  # Seizure came from the earlier paste and is not added again by "no seizures"
    assert [t["status"] for t in names["terms"]] == ["present"] * 5
    # entries that cannot be read: no new analysis, the reasons are said
    assert nothing["renders"] == 0 and nothing["terms"] == names["terms"] and "No phenotype was added. Skipped 2 entries" in nothing["status_line"]
    assert "OMIM:154700 (not an HPO identifier" in nothing["status_line"] and "99999 (a number without the HP: prefix" in nothing["status_line"]
    # one phrase is typed into the box as before: the page did not take it over
    assert phrase["prevented"] is False


def test_the_result_status_names_the_terms_that_were_folded_into_a_more_specific_one(dom):
    """The engine's own warning does not say which ancestors were folded; the page adds the names (UX01 F11)."""
    out = dom("analyze_terms", terms=[SEIZURE, "HP:0002373", MYOPIA])  # Seizure is an ancestor of Febrile seizure
    assert out["page_errors"] == []
    line = out["status_line"]
    assert "Present terms that are ancestors of other present terms were folded into the more specific term." in line
    assert "Folded: Seizure (HP:0001250)." in line
    clean = dom("analyze_terms", terms=[SEIZURE, MYOPIA])
    assert "Folded" not in clean["status_line"]
