"""The reported disease label is a plain string in the data and appears in no text field of the page (VER15-15).

SX3 section 2 types `reported_disease.label` as Quoted, but the spec's own stored example shows a plain string, and the package follows the example
(README, spec conflicts). What stays true either way: the label is the corpus's own text, carried as data, and no header, note or abstention sentence
repeats it.
"""

from .test_lookup import case, leaf_ontology, run, small_corpus

LABEL = "ADVICE-LIKE-LABEL: start the plan today"  # constructed; stands for a corpus label that a downstream guard would refuse


def strings_with_paths(tree, path=""):
    if isinstance(tree, str):
        yield path, tree
    elif isinstance(tree, dict):
        for key, value in tree.items():
            yield from strings_with_paths(value, f"{path}/{key}")
    elif isinstance(tree, list):
        for index, value in enumerate(tree):
            yield from strings_with_paths(value, f"{path}[{index}]")


def test_the_label_is_a_plain_string_in_the_row_and_nowhere_else():
    ontology = leaf_ontology()
    terms = ["L1", "L2", "L3", "L4", "L5"]
    row = case("c1", "p1", terms)
    row["disease"] = {"id": "SYN-D1", "label": LABEL}
    out = run(ontology, small_corpus(ontology, [row], floor=0.5), terms)
    assert out["status"] == "ANSWERED" and out["rows"][0]["reported_disease"] == {"id": "SYN-D1", "label": LABEL}
    assert isinstance(out["rows"][0]["reported_disease"]["label"], str)
    holders = [path for path, text in strings_with_paths(out) if LABEL in text]
    assert holders == ["/rows[0]/reported_disease/label"]
