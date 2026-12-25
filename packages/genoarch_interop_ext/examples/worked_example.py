# SYNTHETIC, not a real person
"""Worked example of genoarch_interop_ext on synthetic input: run it from the package directory with `python examples/worked_example.py`.

Reads the four JSON inputs in this folder (each carries `synthetic_notice`), runs one step per task of the package and prints one line per result. The output
is deterministic and is kept as `worked_example.golden.txt`; a test compares the two. Nothing is sent anywhere and no clock is read.
"""

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parent.parent
for name in ("genoarch_schema", "genoarch_interop", "genoarch_prov", "genoarch_resources", "genoarch_gov", "genoarch_routing"):
    sys.path.insert(0, str(PACKAGES / name))
sys.path.insert(0, str(HERE.parent))

from genoarch_interop import export_level1, import_phenopacket  # noqa: E402
from genoarch_interop_ext import (  # noqa: E402
    Client,
    Crosswalk,
    Dispatcher,
    EndpointRegistry,
    IdempotencyStore,
    build_document,
    build_event,
    build_notebook,
    check_document,
    check_notebook,
    diff_documents,
    export_ro_crate,
    handoff_hgvs,
    prepare_mme_export,
    render_tables,
    upgrade_v1,
    verify,
)
from genoarch_interop_ext.sdk import ApiResponse  # noqa: E402
from genoarch_interop_ext.webhooks import body_bytes  # noqa: E402

SYNTHETIC = "SYNTHETIC, not a real person"


def load(name):
    data = json.loads((HERE / name).read_text(encoding="utf-8"))
    assert data.pop("synthetic_notice") == SYNTHETIC
    return data


def main(out=print):
    out(SYNTHETIC)
    case = import_phenopacket(load("family_trio.input.synthetic.json"), case_id="case_synth00001", created_year=2026).case
    out(
        f"1 import: present={len(case.present_phenotypes)} excluded={len(case.absent_phenotypes)} "
        f"variants={[v.key for v in case.variants]} members={len(case.pedigree)}"
    )
    up = upgrade_v1(load("v1_casespec.input.synthetic.json")["v1_spec"], case_id="case_synth00002", created_year=2026)
    out(f"2 v1 upgrade (D-SF4-1 {up.default_assumed[0]['basis']}): keys={[v.key for v in up.case.variants]} hash={up.case.spec_hash()[:19]}")
    for text in ("NC_000007.14:g.117559590A>G", "NM_000492.4:c.1521_1523del"):
        step = handoff_hgvs(text, build="GRCh38")
        out(f"3 hgvs hand-off: status={step.status} key={step.key} to={step.hand_off_to}")
    xw = Crosswalk.from_document(load("crosswalk.synthetic.json"))
    out(
        f"4 crosswalk: pin={xw.pin().sha256[:12]} gene_key={xw.gene_key('HGNC:9990001')['key']} "
        f"ensembl={xw.map_gene('HGNC:9990001', 'ensembl_gene_id')['value']} "
        f"mondo={xw.disease_key('MIM:999002')['mondo']}"
    )
    attestation = {"scope": "level2_phenotype_variant", "expires_at": "2027-01-31", "revoked_at": None}
    mme = prepare_mme_export(
        case,
        contact={"name": "Synthetic Reviewer", "href": "https://example.invalid/contact"},
        attestation=attestation,
        on=date(2026, 12, 25),
        crosswalk=xw,
        gene_for_variant={"7-100000100-C-T": "HGNC:9990001"},
        include_variants=True,
    )
    variant = mme.artefact["body"]["patient"]["genomicFeatures"][0]["variant"]
    out(f"5 mme (prepared, not sent): start={variant['start']} end={variant['end']} unresolved={len(mme.sidecar['unresolved'])} hash={mme.content_sha256[:12]}")
    tables = render_tables(case, hpo_version="2026-12-09")
    out(f"6 tables: files={sorted(tables.files)} loss={[m['field'] for m in tables.loss_manifest][:3]}")
    level1 = export_level1(case, hpo_version="2026-12-09", created="2026-12-23T00:00:00Z")
    crate = export_ro_crate(load("run_record.synthetic.json"), level1=level1)
    out(f"7 ro-crate: version={crate.version_used} fallback={crate.fallback_used} entities={len(crate.artefact['@graph'])} hash={crate.content_sha256[:12]}")
    notebook = build_notebook("run_abc123", {"pydantic": "2.14.4"})
    out(f"8 notebook: problems={check_notebook(notebook.artefact)} genotypes={notebook.sidecar['includes_genotypes']} lock={notebook.lock_text.split()}")
    doc = build_document()
    changed = build_document()
    changed["components"]["schemas"]["ExportResult"]["properties"].pop("sidecar")
    gate = diff_documents(doc, changed, today=date(2026, 12, 25))
    out(
        f"9 openapi: problems={check_document(doc)} routes={sum(len(v) for v in doc['paths'].values())} "
        f"gate_same={diff_documents(doc, doc, today=date(2026, 12, 25)).ok} "
        f"gate_removed_property={gate.ok} rule={gate.findings[0].rule}"
    )
    sent = []
    store = IdempotencyStore()
    first, again = store.begin("key-1", {"a": 1}, now=0), store.begin("key-1", {"a": 2}, now=1)
    client = Client(type("T", (), {"send": lambda self, r: sent.append(r) or ApiResponse(200, (), b'{"profiles": []}')})(), credential="YOUR_TOKEN_HERE")
    out(f"10 sdk: profiles={client.list_profiles()} request={sent[0].method} {sent[0].path} idempotency={first.kind}/{again.kind}({again.status})")
    registry, secret, log = EndpointRegistry(lambda n: bytes(range(n))), bytes(range(32)), []
    registry.create("https://hooks.example.invalid/receive", ["run.completed"])
    event = build_event("evt_0001", "run.completed", "2026-12-25T10:00:00Z", {"run_id": "run_abc123"})
    Dispatcher(registry, lambda url, headers, body: log.append((headers, body)) or 200, clock=lambda: 1000, sleep=lambda s: None).deliver(event)
    headers, body = log[0]
    out(
        f"11 webhook: delivered={len(log)} verified={verify(secret, headers, body, now=1000).ok} "
        f"body_matches={body == body_bytes(event)} keys={sorted(event['data'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
