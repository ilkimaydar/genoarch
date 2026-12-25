"""Stage envelope, provenance log, registry nodes, connectors bridge, command line and the offline guarantee (tasks B1, B5, B13)."""

import copy
import json
import subprocess
import sys
import textwrap

import pytest
from conftest import EXAMPLES_DIR, PACKAGE_DIR
from genoarch_landscape import cli, connectors_bridge, provenance, registry, synthetic
from genoarch_landscape.engine import run_landscape, run_population
from genoarch_landscape.models import LandscapeInput, PopulationInput
from genoarch_landscape.sources import ReplaySources


@pytest.fixture()
def both(landscape_input, population_input, fixture_data):
    src = ReplaySources(fixture_data)
    return run_landscape(landscape_input, src), run_population(population_input, src)


# ----- stage envelope and provenance -----------------------------------------------------------------------------------------------------------


def test_stage_result_wraps_the_outputs_with_a_case_free_input_hash(both, landscape_input):
    land, _ = both
    inp = LandscapeInput.model_validate(landscape_input)
    result = provenance.to_stage_result(inp, list(land.outputs))
    assert result.stage == "indication_landscape" and result.abstention is None and len(result.input_hash) == 64 and len(result.output_hash) == 64
    other = copy.deepcopy(landscape_input)
    other["case_id"] = "SYNTH-CASE-9999"
    assert (
        provenance.to_stage_result(LandscapeInput.model_validate(other), list(land.outputs)).input_hash == result.input_hash
    )  # the case id is not in the hash
    assert [p.resource_id for p in result.provenance][:2] == ["orphadata_science", "open_targets_platform"] or len(result.provenance) >= 5


def test_input_hash_ignores_node_two_variants(both, population_input):
    _, pop = both
    base = provenance.to_stage_result(PopulationInput.model_validate(population_input), list(pop.outputs))
    changed = copy.deepcopy(population_input)
    changed["targets"][0]["variants"] = [{"id": "SYNTH-VAR-99", "consequence": "stop_gained"}]
    assert provenance.to_stage_result(PopulationInput.model_validate(changed), list(pop.outputs)).input_hash == base.input_hash


def test_all_abstained_node_returns_an_abstention_with_a_resolve_action(landscape_input, fixture_data):
    inp = copy.deepcopy(landscape_input)
    inp["candidates"] = [c for c in inp["candidates"] if c["disease"]["id"] == "SYNTH:DIS_C_GROUP"]
    run = run_landscape(inp, ReplaySources(fixture_data))
    result = provenance.to_stage_result(LandscapeInput.model_validate(inp), list(run.outputs))
    assert result.payload is None and result.abstention is not None
    assert result.abstention.reason == "ambiguous_mapping" and len(result.abstention.detail) <= 300
    assert result.abstention.resolves_with[0].action == "choose_identifier"


def test_events_are_chained_and_verify(both, tmp_path):
    from genoarch_prov import ProvenanceLog, verify_chain

    land, pop = both
    log = ProvenanceLog(tmp_path / "prov.jsonl")
    written = provenance.append_events(log, list(land.outputs), run_id="RUN_SYNTH_1", at="2026-12-23T10:00:00.000Z", node="indication_landscape")
    written += provenance.append_events(log, list(pop.outputs), run_id="RUN_SYNTH_1", at="2026-12-23T10:00:01.000Z", node="addressable_population")
    assert [e["kind"] for e in written].count("stage_succeeded") == 2 and any(e["kind"] == "resource_called" for e in written)
    assert verify_chain(log.path).ok
    text = (tmp_path / "prov.jsonl").read_text(encoding="utf-8")
    assert "SYNTH-CASE" not in text and "SYNTH-VAR" not in text


def test_registry_has_two_t1_nodes_with_exact_determinism_and_a_plan():
    reg = registry.build_registry(lambda x: x, lambda x: x)
    names = [spec.name for spec in reg.specs()] if hasattr(reg, "specs") else None
    assert names is None or set(names) == {"indication_landscape", "addressable_population"}
    spec = reg.get("indication_landscape")
    assert spec.placement.value == "t1_api" and spec.determinism_class.value == "exact" and spec.idempotent
    assert spec.requires == ("candidate_diseases",) and spec.produces == ("indication_landscape",)
    assert reg.get("addressable_population").requires == ("target_assessment",)


# ----- connectors bridge -----------------------------------------------------------------------------------------------------------------------


def test_pubmed_count_through_the_connectors_adapter_equals_the_stored_count(landscape_input, fixture_data):
    transport = connectors_bridge.replay_transport_for(fixture_data)
    bridged = run_landscape(landscape_input, connectors_bridge.ConnectorsPubMedSources(fixture_data, transport))
    plain = run_landscape(landscape_input, ReplaySources(fixture_data))
    assert [o.to_plain() for o in bridged.outputs] == [o.to_plain() for o in plain.outputs]


def test_a_query_the_transport_cannot_answer_is_a_typed_status_not_a_zero(landscape_input, fixture_data):
    transport = connectors_bridge.replay_transport_for({"pubmed": {}})
    out = run_landscape(landscape_input, connectors_bridge.ConnectorsPubMedSources(fixture_data, transport)).outputs[1]
    assert out.literature.status == "NOT_ASSESSED_ERROR" and out.literature.n_pubmed_tiab is None


# ----- command line ----------------------------------------------------------------------------------------------------------------------------


def test_cli_summary_run_render_and_refusals(tmp_path, capsys):
    args = ["--input", str(EXAMPLES_DIR / "s21_input.synthetic.json"), "--fixture", str(EXAMPLES_DIR / "s21_replay_fixture.synthetic.json")]
    for command in ("summary", "run", "render"):
        assert cli.main([command] + args) == 0
        assert capsys.readouterr().out.strip()
    unlabelled = tmp_path / "real.json"
    unlabelled.write_text(json.dumps({"landscape": {}}), encoding="utf-8")
    with pytest.raises(SystemExit, match="SYNTHETIC"):
        cli.main(["summary", "--input", str(unlabelled), "--fixture", str(EXAMPLES_DIR / "s21_replay_fixture.synthetic.json")])


def test_the_example_files_regenerate_byte_for_byte(tmp_path):
    synthetic.write_examples(tmp_path)
    for name in ("s21_input.synthetic.json", "s21_replay_fixture.synthetic.json"):
        assert (tmp_path / name).read_bytes() == (EXAMPLES_DIR / name).read_bytes(), name
    for name in ("s21_input.synthetic.json", "s21_replay_fixture.synthetic.json"):
        head = json.loads((EXAMPLES_DIR / name).read_text(encoding="utf-8"))["_label"]
        assert head.startswith("SYNTHETIC")
    assert "SYNTHETIC, not a real person" in (EXAMPLES_DIR / "s21_input.synthetic.json").read_text(encoding="utf-8")


def test_the_generator_command_writes_the_same_files(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "genoarch_landscape.synthetic", "--out", str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        cwd=PACKAGE_DIR,
        env={"PYTHONPATH": ":".join(sys.path), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert done.returncode == 0, done.stderr[-400:]
    assert (tmp_path / "s21_input.synthetic.json").read_bytes() == (EXAMPLES_DIR / "s21_input.synthetic.json").read_bytes()


# ----- offline guarantee -----------------------------------------------------------------------------------------------------------------------


def test_the_socket_guard_is_active_here():
    import socket

    with pytest.raises(OSError, match="refuse network"):
        socket.create_connection(("example.invalid", 80), timeout=1)
    with pytest.raises(OSError, match="refuse network"):
        socket.getaddrinfo("example.invalid", 80)


def test_importing_and_running_the_library_loads_no_network_client_module():
    """A fresh interpreter: compare `sys.modules` before and after the import and a full run. Never assert a whole module absent (pydantic pulls in
    socket on 3.12)."""
    code = textwrap.dedent(
        """
        import sys, json
        before = set(sys.modules)
        import genoarch_landscape as g
        from genoarch_landscape import synthetic
        from genoarch_landscape.engine import run_landscape, run_population
        from genoarch_landscape.sources import ReplaySources
        src = ReplaySources(synthetic.replay_fixture())
        run_landscape(synthetic.landscape_input(), src); run_population(synthetic.population_input(), src)
        new = sorted(set(sys.modules) - before)
        client = ("http.client", "urllib.request", "ssl", "requests", "httpx", "urllib3", "aiohttp", "ftplib", "smtplib", "xmlrpc.client", "webbrowser",
                  "selenium", "playwright")
        print(json.dumps([m for m in new if m in client or m.split(".")[0] in ("requests", "httpx", "urllib3", "aiohttp", "selenium", "playwright")]))
        """
    )
    siblings = [
        str(PACKAGE_DIR.parent / n)
        for n in ("genoarch_schema", "genoarch_prov", "genoarch_dag", "genoarch_resources", "genoarch_connectors", "genoarch_dossier")
    ]
    env = {"PYTHONPATH": ":".join([str(PACKAGE_DIR)] + siblings), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, check=False, env=env, cwd=str(PACKAGE_DIR))
    assert done.returncode == 0, done.stderr[-500:]
    loaded = json.loads(done.stdout.strip().splitlines()[-1])
    # genoarch_connectors is imported only by the optional bridge, which this run does not import; none of the client modules above may be new
    assert loaded == [], loaded


def test_no_module_of_the_package_opens_a_connection():
    banned = ("urllib.request", "http.client", "requests", "httpx", "socket.socket(", "webbrowser", "subprocess", "os.system", "selenium", "playwright")
    for path in sorted((PACKAGE_DIR / "genoarch_landscape").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in banned:
            assert needle not in text, (path.name, needle)
    assert "import socket" not in "".join(p.read_text(encoding="utf-8") for p in (PACKAGE_DIR / "genoarch_landscape").glob("*.py"))


def test_no_wall_clock_or_random_in_the_package():
    for path in sorted((PACKAGE_DIR / "genoarch_landscape").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for needle in ("datetime.now(", "datetime.utcnow(", "time.time(", "import random", "uuid4(", "os.environ", "getenv("):
            assert needle not in text, (path.name, needle)


def test_the_self_check_script_passes_in_isolated_mode_and_matches_its_saved_output():
    done = subprocess.run(
        [sys.executable, "-I", str(EXAMPLES_DIR / "selfcheck.py")], capture_output=True, text=True, timeout=120, check=False, cwd=str(PACKAGE_DIR)
    )
    assert done.returncode == 0, done.stdout[-600:] + done.stderr[-400:]
    assert done.stdout == (EXAMPLES_DIR / "golden" / "selfcheck.out.txt").read_text(encoding="utf-8")
    assert "FAIL" not in done.stdout and "SUMMARY 14/14 gates pass" in done.stdout


def test_the_readme_shows_the_golden_summary_and_the_required_sections():
    readme = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
    golden = (EXAMPLES_DIR / "golden" / "summary.golden.txt").read_text(encoding="utf-8")
    assert golden in readme
    headings = ("## Worked example", "## Public API", "## Integration shims", "## Spec conflicts and choices", "## What this does not do",
                "## UNVERIFIED and open")
    for heading in headings:
        assert heading in readme
    assert chr(64) not in readme and "SYNTHETIC, not a real person" in readme
