import importlib

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="module")
def client(mini_index, tmp_path_factory):
    import os

    web = tmp_path_factory.mktemp("web")
    (web / "index.html").write_text("<!doctype html><title>Genoarch</title><p>Research use only</p>")
    os.environ["GENOARCH_INDEX"] = str(mini_index)
    os.environ["GENOARCH_CALIBRATION"] = str(mini_index.parent / "calibration.json")
    os.environ["GENOARCH_WEB_DIR"] = str(web)
    import genoarch_api.main as main

    main = importlib.reload(main)
    main.get_engine.cache_clear()
    with TestClient(main.app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["counts"]["diseases"] == 6 and body["default_universe"] == "all"


def test_settings_and_health_carry_fitted_values_and_the_deprecated_calibrated_key_with_the_same_value(client):
    # SCOPE02-009: the field is fitted_values; the old name stays for one documented release (docs/DATA_CARD.md, "Deprecated key")
    health = client.get("/health").json()
    assert isinstance(health["fitted_values"], bool) and health["calibrated"] is health["fitted_values"]
    settings = client.post("/rank", json={"present": ["HP:0001166"], "null_samples": 0}).json()["settings"]
    assert isinstance(settings["fitted_values"], bool) and settings["calibrated"] is settings["fitted_values"]
    overridden = client.post("/rank", json={"present": ["HP:0001166"], "null_samples": 0, "T": 2.0}).json()["settings"]
    assert overridden["fitted_values"] is False and overridden["calibrated"] is False
    schema = client.get("/openapi.json").json()["components"]["schemas"]
    for name in ("Settings", "Health"):
        props = schema[name]["properties"]
        assert "fitted_values" in props and props["calibrated"].get("deprecated") is True and "Deprecated" in props["calibrated"]["description"]


def test_search(client):
    r = client.get("/hpo/search", params={"q": "arachno"})
    assert r.status_code == 200 and r.json()["results"][0]["id"] == "HP:0001166"
    assert client.get("/hpo/search").status_code == 422


def test_rank_next_hypotheses_analyze(client):
    body = {"present": ["HP:0001166", "HP:0001083"], "absent": ["HP:0001250"], "null_samples": 30}
    r = client.post("/rank", json=body)
    assert r.status_code == 200
    j = r.json()
    assert j["genes"][0]["symbol"] == "FBN1" and "open_world" in j["uncertainty"] and j["evidence"]
    n = client.post("/next-phenotypes", json={**body, "n": 3}).json()
    assert len(n["next_phenotypes"]) <= 3
    h = client.post("/hypotheses", json=body).json()
    assert "hypotheses" in h and h["research_use_only"].startswith("Research use only")
    a = client.post("/analyze", json=body).json()
    assert {"diseases", "genes", "next_phenotypes", "hypotheses"} <= set(a)


def test_validation_errors(client):
    assert client.post("/rank", json={"present": []}).status_code == 422
    assert client.post("/rank", json={"present": ["HP:0000006"]}).status_code == 422
    assert client.post("/rank", json={"present": ["HP:0001166"], "mode": "x"}).status_code == 422


def test_method_card_and_static(client):
    m = client.get("/method").json()
    assert m["engine_version"] and m["limitations"] and "Research use only" in m["research_use_only"]
    assert client.get("/openapi.json").status_code == 200
    page = client.get("/")
    assert page.status_code == 200 and "Research use only" in page.text


def test_method_card_serves_the_labelled_strict_block(client):
    m = client.get("/method").json()
    block = m["strict_leave_publication_out"]
    assert "case's own source paper is withheld" in block["label"] and "not peer reviewed" in block["status"]
    # the test client's calibration has no evaluation block, so the card has no labels here
    assert len(block["default_config"]) == 13 and block["source"]["file"] == "E0b_results.tsv"
    assert "evaluation_labels" not in m
