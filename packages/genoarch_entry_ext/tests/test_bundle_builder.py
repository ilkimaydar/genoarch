"""SX2-14 / SX2-D5 / OD-018: the bundle builder from publisher-file fixtures."""

import pytest
from genoarch_entry_ext import bundle_builder as B

FILES = [
    B.PublisherFile("hpo_terms.synthetic.txt", "hpo", b"SYNTHETIC, not a real person\nterm bytes one\n"),
    B.PublisherFile("gnomad_stub.synthetic.txt", "gnomad", b"SYNTHETIC, not a real person\nterm bytes two\n"),
    B.PublisherFile("unread_stub.synthetic.txt", "never_read", b"SYNTHETIC, not a real person\nterm bytes three\n"),
]
CLASSES = {"hpo": "A", **B.DEFAULT_CLASSES}
ASOF = "2026-12-01"


def build(**kw):
    return B.build_site_bundle(FILES, ASOF, classes=kw.pop("classes", CLASSES), **kw)


def test_default_is_site_built_for_every_file_and_the_labels_say_so():
    built = build()
    assert B.DISTRIBUTION == "site_built" and built.labels == ("DEFAULT_ASSUMED SX2-D5(b)", "DEFAULT_ASSUMED OD-018(A)")
    assert built.source_counts() == {"site_fetches_from_publisher": 3}


def test_gnomad_is_class_c_and_an_unlisted_resource_is_unread_u_never_a_guess():
    built = build()
    assert built.classes == {"gnomad_stub.synthetic.txt": "C", "hpo_terms.synthetic.txt": "A", "unread_stub.synthetic.txt": "U"}
    assert built.unread == ("unread_stub.synthetic.txt",)


def test_another_distribution_changes_the_output_and_only_a_and_b_become_mirrors():
    site = build()
    ab = build(distribution="platform_ab")
    assert ab.source_counts() == {"platform_mirror": 1, "site_fetches_from_publisher": 2}
    assert {e.name: e.source for e in ab.manifest.files}["hpo_terms.synthetic.txt"] == "platform_mirror"
    assert {e.name: e.source for e in ab.manifest.files}["gnomad_stub.synthetic.txt"] == "site_fetches_from_publisher"
    assert site.manifest != ab.manifest


def test_the_start_time_check_accepts_the_bytes_and_refuses_an_altered_file():
    built = build()
    assert B.verify_built(built, FILES)
    altered = [B.PublisherFile(FILES[0].name, "hpo", FILES[0].content + b"x"), *FILES[1:]]
    assert not B.verify_built(built, altered)


def test_bad_input_is_refused():
    with pytest.raises(ValueError):
        build(distribution="platform_all")
    with pytest.raises(ValueError):
        B.build_site_bundle([FILES[0], FILES[0]], ASOF, classes=CLASSES)
    with pytest.raises(ValueError):
        build(classes={"hpo": "Z"})
    with pytest.raises(ValueError):
        B.build_site_bundle(FILES, "not-a-date", classes=CLASSES)


def test_the_same_input_gives_the_same_manifest_bytes():
    assert build().manifest.model_dump_json() == build().manifest.model_dump_json()
