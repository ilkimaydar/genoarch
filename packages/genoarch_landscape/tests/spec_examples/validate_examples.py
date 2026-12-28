#!/usr/bin/env python3
"""Validate the SYNTHETIC S21 example against both schemas, recompute every derived field with the reference rules,
check cross-field arithmetic and the query-minimisation invariant, and confirm that deliberately broken outputs are rejected.
Needs the jsonschema package.  Run:  python3 -I validate_examples.py   (no network is used)"""
import copy, json, os, sys
sys.dont_write_bytecode = True      # keep the examples directory free of caches
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jsonschema import Draft202012Validator as V
import s21_rules as R

here = os.path.dirname(os.path.abspath(__file__))
load = lambda n: json.load(open(os.path.join(here, n), encoding="utf-8"))
ex, sin, sout = load("S21_worked_example.synthetic.json"), load("s21_input.schema.json"), load("s21_output.schema.json")
vin, vout = V(sin), V(sout)
ok = True

def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("pass: " if cond else "FAIL: ") + name + ("" if cond else "  " + str(detail)))

print(ex["_label"])
for node in ("landscape", "population"):
    errs = list(vin.iter_errors(ex[node]["input"]))
    check(f"{node} input valid", not errs, [e.message[:90] for e in errs][:3])
    for o in ex[node]["outputs"]:
        errs = list(vout.iter_errors(o))
        who = o.get("candidate", {}).get("disease", {}).get("id") or o["target"]["gene"]
        check(f"{node} output {who} valid", not errs, [e.message[:90] for e in errs][:3])

# ---- recomputation: landscape
def recompute_landscape(o):
    out = []
    if o["status"] == "ABSTAINED":
        oc, rs = R.stop_rule(o["mapping"]["status"], None)
        out.append(("stop_rule", (oc, rs) == (o["stop_rule"]["outcome"], o["stop_rule"]["reasons"])))
        a = o["abstentions"][0]
        want = R.T_AMBIGUOUS.format(label=o["candidate"]["disease"]["label"], n=len(o["mapping"]["orpha"]), ids=", ".join(o["mapping"]["orpha"]))
        out.append(("abstention message equals template", a["message"] == want))
        return out
    m, r = o["maturity"], R.maturity(o)
    for k in ("stratum", "rule_id", "off_sequence", "floor_only"):
        out.append((f"maturity.{k}", m[k] == r[k]))
    out.append(("maturity.rungs", m["rungs"] == R.rungs(R.facts(o))))
    out.append(("ledger stratum equals maturity stratum", o["risk_ledger"]["stratum"] == m["stratum"]))
    out.append(("epidemiology band", o["epidemiology"]["band_per_100k"] == R.band(o["epidemiology"]["rows"])))
    out.append(("literature discordance flag", o["literature"]["discordant"] == R.discordant(o["literature"]["n_pubmed_tiab"], o["literature"]["n_open_targets"])))
    oc, rs = R.stop_rule(o["mapping"]["status"], o["therapy_triage"]["status"])
    out.append(("stop rule", (oc, rs) == (o["stop_rule"]["outcome"], o["stop_rule"]["reasons"])))
    out.append(("unmet-need statement equals template", o["unmet_need_statement"] == R.unmet_need_statement(o)))
    t = o["trials"]
    out.append(("trials: interventional <= total per key", all(k["n_interventional"] <= k["n_total"] for k in t["by_key"])))
    out.append(("trials: union between max and sum of keys", max(k["n_total"] for k in t["by_key"]) <= t["union_n"] <= sum(k["n_total"] for k in t["by_key"])))
    out.append(("trials: status counts sum to union", sum(t["status_counts"].values()) == t["union_n"]))
    d = o["designations"]["us"]
    out.append(("designations: total equals M1+M2+M3", d["n_designations"] == sum(d["match_level_counts"].values())))
    return out

for o in ex["landscape"]["outputs"]:
    for name, good in recompute_landscape(o):
        check(f"recomputed [{o['candidate']['disease']['id']}] {name}", good)

# ---- recomputation: population
for o, tgt in zip(ex["population"]["outputs"], ex["population"]["input"]["targets"]):
    gd = R.group_definition(tgt["s09"]["modalities_supported"])
    c = o["counts"]
    label, rule_id, basis = R.frame(gd, c["n_variant_observations"], c["n_group_variants"])
    check(f"recomputed [{o['target']['gene']}] group definition", o["group_definition"] == gd)
    check(f"recomputed [{o['target']['gene']}] frame", (o["frame"]["label"], o["frame"]["rule_id"], o["frame"]["basis"]) == (label, rule_id, basis))
    n = {"variant": c["n_variant_observations"], "mechanism_group": c["n_group_variants"]}.get(gd)
    want = R.T_FRAME_NA if label == "not_assessable" else R.T_FRAME.format(
        label=label, rule_id=rule_id, group=R.GROUP_PHRASE[gd], n=n, sources=", ".join(s["name"] for s in c["sources"]), date=c["sources"][0]["retrieved_utc"][:10])
    check(f"message equals template [{o['target']['gene']}]", o["message"] == want)
    check(f"haplospecific hint present iff variant-level group [{o['target']['gene']}]", bool(o.get("hints")) == (gd == "variant"))

# ---- query minimisation: nothing case-specific may appear in an outbound value
secrets = {ex["landscape"]["input"]["case_id"]} | {v["id"] for t in ex["population"]["input"]["targets"] for v in t["variants"]}
allowed_kinds = set(sout["$defs"]["outbound"]["properties"]["key_kind"]["enum"])
leaks = [q for n in ("landscape", "population") for o in ex[n]["outputs"] for q in o["outbound_queries"]
         if q["key_kind"] not in allowed_kinds or any(s in q["value"] for s in secrets)]
check("no outbound query carries a case id, a variant id or a disallowed key kind", not leaks, leaks[:2])

# ---- schema-level invariants: each broken copy must be rejected
land = ex["landscape"]["outputs"]
pop = ex["population"]["outputs"]
def rejected(base, fn):
    o = copy.deepcopy(base); fn(o); return not vout.is_valid(o)

cases = [
 ("K4 stratum while therapy status is NO_THERAPY_FOUND_IN_SCOPE", land[0], lambda o: o["therapy_triage"].update(status="NO_THERAPY_FOUND_IN_SCOPE", rows=[])),
 ("THERAPY_FOUND with no rows", land[0], lambda o: o["therapy_triage"].update(rows=[])),
 ("NO_THERAPY_FOUND_IN_SCOPE without a search date", land[1], lambda o: o["therapy_triage"]["scope"].pop("searched_on")),
 ("NO_THERAPY_FOUND_IN_SCOPE with an empty source list", land[1], lambda o: o["therapy_triage"]["scope"].update(sources=[])),
 ("therapy found but outcome is plain proceed", land[0], lambda o: o["stop_rule"].update(outcome="proceed", reasons=[])),
 ("trial counts not marked as a lower bound", land[1], lambda o: o["trials"].update(lower_bound=False)),
 ("replay output that still carries status counts", land[1], lambda o: o["trials"].update(existence_only=True)),
 ("EU designations not assessed but counts present", land[1], lambda o: o["designations"]["eu"].update(n_designations=2)),
 ("manifestation-only therapy row (M3) accepted", land[0], lambda o: o["therapy_triage"]["rows"][0].update(match_level="M3")),
 ("manifestation-directed therapies claimed as assessed", land[0], lambda o: o["therapy_triage"].update(manifestation_directed="ASSESSED")),
 ("outbound query keyed by a variant", land[1], lambda o: o["outbound_queries"].append({"resource": "clinvar_eutils", "key_kind": "variant", "value": "X"})),
 ("outbound query keyed by a case id", land[1], lambda o: o["outbound_queries"].append({"resource": "pubmed_eutils", "key_kind": "case_id", "value": "X"})),
 ("calibration claim: guarantee stratum", land[1], lambda o: o["risk_ledger"].update(guarantee="stratum")),
 ("calibration claim: alpha spent", land[1], lambda o: o["risk_ledger"].update(alpha_spent=0.1)),
 ("abstained output that still shows counts", land[2], lambda o: o.update(trials=copy.deepcopy(land[1]["trials"]))),
 ("abstained output with outcome proceed", land[2], lambda o: o["stop_rule"].update(outcome="proceed", reasons=[])),
 ("abstained output with no abstention record", land[2], lambda o: o.update(abstentions=[])),
 ("missing research-use-only line", land[1], lambda o: o.pop("ruo")),
 ("individualized label with three variant-level observations", pop[2], lambda o: o["counts"].update(n_variant_observations=3)),
 ("count not marked as a lower bound", pop[0], lambda o: o["counts"].update(lower_bound=False)),
 ("no group definition but a frame label other than not_assessable", pop[0], lambda o: o.update(group_definition=None)),
]
for name, base, fn in cases:
    r = rejected(base, fn)
    check("rejected: " + name, r)

# ---- recomputation must also catch a stored value that the schema cannot see
t = copy.deepcopy(land[0]); t["maturity"]["stratum"] = "K3"
check("recomputation catches a wrong stored stratum", dict(recompute_landscape(t))["maturity.stratum"] is False)
t = copy.deepcopy(pop[0]); t["frame"]["label"] = "individualized"
check("recomputation catches a wrong stored frame", (t["frame"]["label"], t["frame"]["rule_id"], t["frame"]["basis"]) !=
      R.frame(R.group_definition(["allele_selective_reduction"]), 4, 11))

print("ALL CHECKS PASS" if ok else "FAILURES")
sys.exit(0 if ok else 1)
