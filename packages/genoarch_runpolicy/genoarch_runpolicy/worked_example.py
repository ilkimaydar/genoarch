"""The worked example: one synthetic walk through F6a, F2b and F6d, printed as plain text (README section "Worked example").

`python -m genoarch_runpolicy` prints the report for `examples/worked_example_input.synthetic.json`; a test compares it with
`examples/golden/worked_example.out.txt`.
Every name, date, number and hash in the input is invented ("SYNTHETIC, not a real person"). Nothing here is a finding about a person, and the stand-in
checks for the F3 privacy assessment and the F6c seal are marked as stand-ins in the output. The report holds no path, no clock reading and no random value,
so two runs print the same bytes.
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from .audit import AuditLog, format_utc, parse_utc
from .budget import parse_bindings
from .bundle import BundleManifest, build_manifest, check_bundle, check_policy_against_bundle
from .canary import canary_forms
from .chain import LocalAuditChain, verify_chain
from .dispatch import DispatchContext, dispatch, release_dates
from .export import ExportBlocked, LocalCase, build_level1_export, check_export, derive_canaries, write_export
from .guard import check_invariants
from .harness import canary_rows
from .header import budget_lines, release_header, run_start_detail, settings_tried, stamp_request
from .importcheck import recheck_import
from .local import EgressGuard, LocalProfile, NetworkProbe, start_guard
from .policy import RunPolicy
from .refusal import Actor, guarded_release, refuse, reinstate, review_message, review_state

DEFAULT_INPUT = Path(__file__).resolve().parent.parent / "examples" / "worked_example_input.synthetic.json"
SYNTHETIC_HEADER = "SYNTHETIC, not a real person"  # the label every input and the first line of the report carry


def load_input(path: Optional[Path] = None) -> Dict[str, Any]:
    """Read the worked-example input (the packaged one when no path is given)."""
    return json.loads(Path(path or DEFAULT_INPUT).read_text(encoding="utf-8"))


def _section(lines: List[str], title: str) -> None:
    lines.extend(["", f"== {title} =="])


def _f6a(data: Mapping[str, Any], lines: List[str]) -> None:
    _section(lines, "F6a run policy")
    spec = data["f6a"]
    policies = {name: RunPolicy.model_validate(raw) for name, raw in spec["policies"].items()}
    bindings = parse_bindings(spec["bindings"])
    context = DispatchContext(
        holdings={name: release_dates(values) for name, values in spec["held_snapshots"].items()},
        bindings=bindings,
        calibration_sets=spec["calibration_sets"],
        strata=spec["strata"],
        stage_needs=spec["stage_needs"],
    )
    stages = list(spec["stages"])
    base = policies["baseline"]
    lines.append(f"baseline policy hash: {base.policy_hash}")
    lines.append(f"same settings under another name: {policies['baseline_renamed'].policy_hash == base.policy_hash} (same hash)")
    request = stamp_request(base, governance_id=spec["governance_id"], stages=["phenotype_rank"], ceiling_credits=10)
    lines.append(f"stamped request: profile_hash {request.profile_hash[:12]}, knowledge_asof {request.knowledge_asof}")

    ok = dispatch(base, request, stages, context)
    lines.append(
        f"dispatch baseline: started {','.join(ok.started)}; budget not applicable: {','.join(ok.budget_not_applicable)}; "
        f"carry-forward handed on: {ok.carry_forward}"
    )
    for stage, ids in ok.excluded_stages.items():
        lines.append(f"  stage {stage} loses {','.join(ids)} to the exclusions")
    wrong = dispatch(base, {"profile_hash": base.policy_hash, "knowledge_asof": "2024-06-01"}, stages, context)
    lines.append(f"dispatch with another as-of date in the request: {wrong.refusal.code}; started {len(wrong.started)}")
    lines.append(f"  {wrong.refusal.text}")
    for name in ("too_early", "tight_budget"):
        policy = policies[name]
        result = dispatch(policy, stamp_request(policy, governance_id=spec["governance_id"], stages=["phenotype_rank"], ceiling_credits=10), stages, context)
        lines.append(f"dispatch {name}: {result.refusal.code}; started {len(result.started)}; resolves with {','.join(result.refusal.resolves_with)}")
        lines.append(f"  {result.refusal.text}")

    log = AuditLog()
    for run in spec["run_plan"]:
        log.append("run.start", at=spec["at"], actor_type="user", case_id=spec["case_id"], **run_start_detail(policies[run["policy"]], "t1", run["version"]))
    tried_version = settings_tried(log, spec["case_id"], "aaaaaaaaaaaa")
    tried_case = settings_tried(log, spec["case_id"])
    lines.append(f"settings tried: version aaaaaaaaaaaa {tried_version}, whole case {tried_case} ({len(spec['run_plan'])} runs, one of them a rename)")
    lines.append("run header:")
    # the header goes through the guard because the policy name is user text (VER15-25)
    released, header = release_header(log, base, tried_version, budget_lines(base, stages, bindings), spec["at"])
    if released:
        lines.extend("  " + text for text in header)
    else:
        lines.append("  " + header["message"])
    bundle = BundleManifest.model_validate(
        {"bundle_asof": data["f6d"]["bundle_asof"], "files": [{"name": "x.tsv", "sha256": "0" * 64, "licence_class": "A", "source": "platform_mirror"}]}
    )
    early = check_policy_against_bundle(policies["too_early"], bundle)
    lines.append(f"a policy dated before the local bundle ({bundle.bundle_asof}) is refused offline: {early.code}")


def _f2b(data: Mapping[str, Any], lines: List[str]) -> None:
    _section(lines, "F2b output guard")
    spec = data["f2b"]
    log = AuditLog()
    for item in spec["outputs"]:
        ok, result = guarded_release(log, stage=item["stage"], target=item["target"], output=item["output"], at=spec["at"])
        if ok:
            lines.append(f"{item['target']}: released unchanged")
        else:
            lines.append(f"{item['target']}: withheld by rule {result['rule']}")
            lines.append(f"  {result['message']}")
    row = log.rows[0]
    lines.append(f"refusal events written: {len(log.rows)}; action {row['action']}; detail keys {','.join(sorted(row['detail']))}; outcome {row['outcome']}")
    found = bool(canary_rows(log, [spec["canary"]]))
    lines.append(f"canary found in any audit row, in any of its encodings: {found} (distinct forms searched: {len(canary_forms(spec['canary']))})")
    lines.append(f"fewer-than-three rule on a two-row ranked list: {check_invariants(spec['two_row_output'])}")
    sg = AuditLog()
    for stamp in spec["deny_times"]:
        refuse(sg, stage="S11", rule="SG2-R1", target="tgt_synth001", at=stamp, action="scope_guard.deny", library="scope-lib-0.1")
    state = review_state(sg.rows, spec["at"])
    lines.append(f"{len(spec['deny_times'])} scope-guard denials inside 24 hours: review_required {state['review_required']} (basis {state['basis']})")
    lines.append(f"  {review_message(state)}")
    lines.append(f"reinstate by a service account: {reinstate(sg, Actor('service', 2, 'operator'), spec['at'])}")
    lines.append(f"reinstate by a human at assurance level 1: {reinstate(sg, Actor('human_session', 1, 'operator'), spec['at'])}")
    lines.append(f"reinstate by an operator in a human session at level 2: {reinstate(sg, Actor('human_session', 2, 'operator'), spec['at'])}")
    lines.append(f"review_required after reinstatement: {review_state(sg.rows, spec['at'])['review_required']}")


def _f6d(data: Mapping[str, Any], lines: List[str]) -> None:
    _section(lines, "F6d local profile")
    spec = data["f6d"]
    profile = LocalProfile.model_validate(spec["profile"])
    chain = LocalAuditChain()
    refused = start_guard(profile, NetworkProbe.model_validate(spec["probes_network_on"]), chain)
    lines.append(f"start with a network reachable: start {refused.start}, {refused.code}")
    lines.append(f"  {refused.message}")
    started = start_guard(profile, NetworkProbe.model_validate(spec["probes_ok"]), chain)
    lines.append(f"start with loopback only: start {started.start}")

    meta = {name: (pair[0], pair[1]) for name, pair in spec["bundle_meta"].items()}
    manifest = build_manifest(spec["bundle_files"], meta, spec["bundle_asof"])
    lines.append(f"bundle manifest: asof {manifest.bundle_asof}; " + ", ".join(f"{f.name}={f.licence_class}/{f.source}" for f in manifest.files))
    lines.append(f"bundle check: start {check_bundle(manifest, spec['bundle_files']).start}")
    altered = dict(spec["bundle_files"], **{"table_demo.tsv": spec["bundle_files"]["table_demo.tsv"] + "x"})
    mismatch = check_bundle(manifest, altered)
    lines.append(f"bundle check with one altered file: start {mismatch.start}, {mismatch.code}, differing {','.join(mismatch.differing)}")
    lines.append(f"  {mismatch.message}")

    guard = EgressGuard(profile, chain)
    lines.append(f"outbound attempt (external, tcp): allowed {guard.attempt(dest_class='external', kind='tcp')}")
    lines.append(f"outbound attempt (dns, udp): allowed {guard.attempt(dest_class='dns', kind='udp')}")

    case = LocalCase.model_validate(spec["case"])
    seed = hashlib.sha256(spec["reference_seed"].encode("utf-8")).digest()
    export = build_level1_export(case, spec["run_record"], ref_key=seed, manifest=manifest, candidates=spec["candidates"])
    lines.append(f"export keys: {','.join(sorted(export))}")
    lines.append(f"export case_ref {export['case_ref']}; content_sha256 {export['content_sha256'][:12]}; notice: {export['ruo_notice']}")
    lines.append("loss manifest: " + "; ".join(f"{i['class']} {i.get('dropped', i.get('replaced_by'))}" for i in export["loss_manifest"]))
    canaries = derive_canaries(case)
    lines.append(f"canaries derived from the local case: {len(canaries)}; found in the export: {len(check_export(export, canaries))} findings")
    leaky = dict(export, variants=spec["case"]["variants"])
    kinds = sorted({f.kind for f in check_export(leaky, canaries)})
    lines.append(f"an export that carried the variants would be stopped ({','.join(kinds)})")
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "export.json"
        try:
            write_export(target, leaky, chain)
        except ExportBlocked as blocked:
            lines.append(f"write of the leaky export: {blocked.code}; file written {target.exists()}")
        write_export(target, export, chain)
        body = target.read_bytes()
    lines.append(f"write of the derived-only export: {len(body.splitlines())} line, sha256 {hashlib.sha256(body).hexdigest()[:12]}")
    anchor = chain.anchor()
    lines.append(f"local audit chain: {len(chain.rows)} rows, verifies {verify_chain(chain.rows, anchor).ok}")
    lines.append("  rows: " + "; ".join(f"{r['seq']} {r['action']} {r['outcome']}" for r in chain.rows))
    tampered = [dict(r, detail=dict(r["detail"])) for r in chain.rows]
    tampered[2]["outcome"] = "allowed"
    broken = verify_chain(tampered)
    lines.append(f"after editing row 3: verifies {broken.ok}, first bad row {broken.bad_seq} ({broken.code})")
    cut = chain.rows[:-1]
    lines.append(f"after cutting the last row, without an anchor: verifies {verify_chain(cut).ok}; with the kept anchor: {verify_chain(cut, anchor).code}")

    bare = recheck_import(export)
    lines.append(
        f"import re-check with no F3 or F6c check supplied: accepted {bare.accepted} "
        f"(profile {bare.profile_status}, assess {bare.assess_status}, seal {bare.seal_status})"
    )
    stand_in = recheck_import(export, assess=lambda _export: [], verify_seal=lambda _record: True)
    lines.append(f"import re-check with always-pass stand-ins for F3 and F6c: accepted {stand_in.accepted}; origin: {stand_in.origin}")


def build_report(data: Mapping[str, Any]) -> str:
    """The full report text for a worked-example input (a final newline included). An input without the exact header label is refused (VER15-13)."""
    if not isinstance(data, Mapping) or data.get("label") != SYNTHETIC_HEADER:
        raise ValueError(f"the input must carry the label {SYNTHETIC_HEADER!r}")
    stamp = format_utc(parse_utc(data["f6a"]["at"]))
    lines: List[str] = [str(data["label"]), "Research use only. Nothing below is a finding about a person.", f"fixed reference time: {stamp}"]
    _f6a(data, lines)
    _f2b(data, lines)
    _f6d(data, lines)
    return "\n".join(lines) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Print the report. One optional argument: a path to another input file with the same shape."""
    args = list(sys.argv[1:] if argv is None else argv)
    data = load_input(Path(args[0]) if args else None)
    sys.stdout.write(build_report(data))
    return 0
