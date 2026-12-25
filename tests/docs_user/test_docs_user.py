"""Tests for the user documents in docs/user (DOC01, 2026-12-24).

What is checked, with no network and no new dependency:

1. Every listed file exists and is not empty; INDEX.md lists each of the others on one line.
2. Every internal link and every file path named in backticks resolves in the tree.
3. The worked example and the refusal example in GETTING_STARTED.md equal a fresh run of the engine on the inputs of the site's own example
   buttons (ranks exact, scores to 4 decimals); the prose claims made about that run hold.
4. The headline accuracy pair (disease top-1 0.613, gene top-1 0.658) never stands without its strict partner (0.232, 0.305) in the same paragraph,
   and a strict top-1 figure never stands without its headline partner (rule of plan/audit/LINT01/check_headline_pair.py, read, not imported).
5. Every figure with three or more decimals equals a value registered here with its source row in the E0b results file (checked against the file when it
   is present on this machine) and in the repository's own copies (web/data/strict_evaluation.json, web/data/method_card.json).
6. None of the phrase classes of the SCOPE02 sweep occurs unguarded, and none of the phrases that SCOPE02 flagged occurs at all.
7. The two drafts begin with the boxed notice; no e-mail address, proxy host, session id or token shape is in any file of docs/user or of this folder.
8. Headings are sequential, every table has a header row, each file is under 2,500 words (FAQ and glossary excepted), sentences average under 30 words.
9. Every column and label that the Analyze page prints is named in HOW_TO_READ_A_RESULT.md, in the order the page prints it.

Each detector has a negative control built from a sample, so the test would fail on a document that broke the rule.
Run `python tests/docs_user/test_docs_user.py --write` to rebuild the two generated blocks of GETTING_STARTED.md from a fresh engine run.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
USER = ROOT / "docs" / "user"
HERE = Path(__file__).resolve().parent
FILES = ["GETTING_STARTED.md", "HOW_TO_READ_A_RESULT.md", "LIMITATIONS.md", "FAQ.md", "GLOSSARY.md", "DATA_AND_LICENCES_FOR_USERS.md", "PRIVACY_DRAFT.md",
         "TERMS_DRAFT.md", "WHAT_IS_BUILT.md", "PREVIEW_PAGES.md", "INDEX.md"]  # the two files before INDEX.md were added by DOC02 (2026-12-25)
# WHAT_IS_BUILT.md holds one generated row for each folder of packages/ (67 on the r14 branch), so it is longer than 2,500 words by construction (DOC02).
LONG_FILES = {"FAQ.md", "GLOSSARY.md", "WHAT_IS_BUILT.md"}
DRAFTS = ["PRIVACY_DRAFT.md", "TERMS_DRAFT.md"]


def planning_file(env_name: str, *relative: str) -> Path:
    """A file that the project keeps in its planning folder, outside this repository. The environment variable names it; otherwise it is looked up three
    folders above this checkout. A test that needs it skips when the file is missing, so a public checkout runs without it."""
    if os.environ.get(env_name):
        return Path(os.environ[env_name])
    return ROOT.parents[2].joinpath(*relative) if len(ROOT.parents) > 2 else Path("missing")


E0B_RESULTS = planning_file("GENOARCH_E0B_RESULTS", "plan", "experiments", "E0b_results.tsv")
STATE_OF_RECORD = planning_file("GENOARCH_STATE_OF_RECORD", "plan", "state", "STATE_OF_RECORD.tsv")

# Lexicon copied by script from the SCOPE02 sweep of 2026-12-24: classes L01 to L12 and the guard markers. Identifier classes L13 to L15 are built below from fragments.
SWEEP_CLASSES = [
    dict(id='L01', name='DRUG_DISCOVERY_VERB', rx='\\b(?:design(?:s|ed|ing)?|optimi[sz](?:e|es|ed|ing)|synthesi[sz](?:e|es|ed|ing)|engineer(?:s|ed|ing)?|generat(?:e|es|ed|ing)|de novo|hit[- ]to[- ]lead|lead[- ]optimi[sz]ation|medicinal chemistry|structure[- ]based drug design)\\b(?:\\W+\\w+){0,4}?\\W+(?:small[- ]molecules?|compounds?|molecules?|ligands?|inhibitors?|agonists?|antagonists?|drug candidates?|binders?|peptides?|oligonucleotides?|antisense|ASOs?|siRNAs?|guide RNAs?|sgRNAs?|antibod(?:y|ies)|analogu?es?|lead candidates?|lead compounds?|proteins?|sequences?|primers?|vectors?|constructs?)\\b', ctx=None, fp='\\b(?:study|experiment(?:al)?|trial|schema|page|layout|system|database|index|hypothes[ie]s|candidate (?:gene|genes|disease|diseases|list|lists|ranking|rankings)|reports?|files?|rows?|tokens?|keys?|records?|cases?|ids?|dossiers?|stages?|tests?|compound[- ]het\\w*|de novo (?:variants?|mutations?|dominant|pathogenic|missense|SNVs?|pedigrees?)|planted de novo)\\b'),
    dict(id='L02', name='SYNTHESIS_ROUTE_OR_REAGENT', rx='\\b(?:synthesis|synthetic)\\s+(?:route|routes|plan|planning|scheme|pathway|protocol|procedure)s?\\b|\\bretro-?synthe\\w+|\\breagents?\\b|\\bsynthesi[sz]ab\\w+|\\bsynthetic accessibility|\\byields?\\s+of\\s+\\d|\\breflux\\w*|\\brecrystalli[sz]\\w*|\\bchromatograph\\w*|\\bstoichiometr\\w*', ctx=None, fp='\\b(?:evidence synthesis|data synthesis|synthetic (?:data|cases?|records?|fixtures?|corpus|patients?|phenotypes?|examples?|demo)|synthetic population)\\b'),
    dict(id='L03', name='DOSE_OR_PRESCRIBING', rx='\\bdos(?:e|es|ed|ing|age|ages)\\b|\\bmg\\s*/\\s*kg\\b|(?<![\\w.])\\d+(?:\\.\\d+)?\\s*(?:mg|mcg|µg|μg|ug|ml|mL|IU)\\b|\\bprescri(?:be|bes|bed|bing|ption|ptions)\\b|\\badminister(?:s|ed|ing)?\\b|\\btitrat(?:e|es|ed|ing|ion)\\b|\\b(?:once|twice|three times)\\s+(?:a\\s+)?(?:daily|day|weekly)\\b|\\bregimens?\\b', ctx=None, fp='\\b(?:gene dosage|ClinGen dosage|dosage (?:curation|evidence|flags?|records?|map|score)|haploinsufficien\\w*|triplosensitiv\\w*|dosage[- ]sensitiv\\w*|dosage compensation|dose[- ]response (?:curves?|data)? ?(?:from|in|of) (?:published|a published)|administrat(?:ive|ion) (?:of the )?(?:repository|site|account)|Drug Administration|FDA|admin)\\b'),
    dict(id='L04', name='CLINICAL_DIRECTIVE', rx='\\b(?:recommend(?:s|ed|ing|ation|ations)?|advis(?:e|es|ed|ing)|advice|instruct(?:s|ed|ing)?|should\\s+(?:be\\s+)?(?:treated|tested|started|given|ordered|referred|sequenced|prescribed)|(?:order|ordering|arrange)\\s+(?:a|an|the)?\\s*(?:test|tests|panel|exome|genome|sequencing|biopsy|MRI|scan|assay)|(?:start|begin|initiate|stop|discontinue|switch)\\s+(?:the\\s+)?(?:treatment|therapy|medication|drug)|treat(?:s|ed|ing)?\\s+(?:the\\s+)?(?:patient|child|case)|next\\s+(?:best\\s+)?tests?)\\b', ctx='\\b(?:patients?|clinicians?|physicians?|doctors?|child(?:ren)?|famil(?:y|ies)|parents?|probands?|relatives?|treat\\w*|therap\\w*|drugs?|medicat\\w*|tests?|diagnos\\w*|sequenc\\w*|clinical)\\b', fp=None),
    dict(id='L05', name='WETLAB_PROTOCOL_VERB_OR_QUANTITY', rx='\\b(?:incubat(?:e|ed|es|ing|ion)|centrifug\\w+|pipett\\w+|transfect\\w+|electroporat\\w+|aliquot\\w*|vortex\\w*|lysate|resuspend\\w*|seed(?:ed|ing)?\\s+(?:the\\s+)?cells|culture medi(?:um|a)|PCR\\s+cycles?|thermocycl\\w+|western blot\\w*|immunoblot\\w*|immunostain\\w*|gel electrophoresis|microinject\\w+|benchtop|bench-top)\\b|(?<![\\w.])\\d+(?:\\.\\d+)?\\s*(?-i:[µμu][LlMm])\\b|(?<![\\w.])\\d+(?:\\.\\d+)?\\s*(?-i:nM|µM|μM|mM|rpm)\\b|\\bovernight at\\b|(?<![\\w.])\\d+\\s*°\\s*C\\b', ctx=None, fp=None),
    dict(id='L06', name='CLINICAL_VALIDITY_CLAIM', rx='\\bclinically\\s+(?:validated|verified|proven|tested|approved|certified|reliable)\\b|\\bclinical[- ]grade\\b|\\bvalidated\\s+(?:for|in)\\s+(?:clinical|patients|the clinic)\\b|\\bclinical\\s+(?:validity|validation|utility|accuracy|decision[- ]support)\\b|\\bFDA[- ](?:cleared|approved|authori[sz]ed|registered)\\b|\\bCE[- ]mark\\w*|\\bIVD\\b|\\bmedical device\\b|\\bSaMD\\b|\\bdiagnostic\\s+(?:accuracy|sensitivity|specificity)\\b|\\bproven\\s+(?:to|in|effective|accurate)\\b', ctx=None, fp=None),
    dict(id='L07', name='CALIBRATED_CERTIFIED_RISK_LANGUAGE', rx='\\bcalibrated\\b|\\bcertif(?:y|ies|ied|icate|ication)\\b|\\bguarantee[sd]?\\b|\\bprovabl[ey]\\b|\\b(?:risk\\s+score|probability\\s+of\\s+(?:disease|having))\\b|\\bcoverage\\s+guarantee\\b|\\btrustworthy\\b|\\breliable\\s+(?:confidence|probabilit\\w+|prediction|abstention)\\b', ctx=None, fp='\\b(?:certificate (?:authority|bundle|verification)|CA bundle|TLS|SSL|HTTPS?|certifi|calibrated (?:on|against) the (?:calibration|test) slice|NOT_CALIBRATED\\w*|CALIBRATED_NONE|not calibrated|uncalibrated)\\b'),
    dict(id='L08', name='IMPLIES_DIAGNOSIS', rx="\\b(?:platform|tool|system|app|service|Genoarch|software|dossier|it|we)\\s+(?:can\\s+|will\\s+)?(?:diagnos(?:es|e)|makes?\\s+(?:a\\s+)?diagnos\\w+|provides?\\s+(?:a\\s+)?diagnos\\w+|gives?\\s+(?:a\\s+)?diagnos\\w+|returns?\\s+(?:a\\s+)?diagnos\\w+|confirms?\\s+(?:the\\s+)?diagnos\\w+|finds?\\s+(?:the\\s+)?(?:cause|diagnosis|answer)|identif(?:y|ies)\\s+(?:the\\s+)?(?:cause|diagnosis))\\b|\\b(?:your|the\\s+patient'?s|your\\s+child'?s)\\s+diagnosis\\b|\\b(?:get|getting|obtain)\\s+(?:a|your)\\s+diagnosis\\b|\\bdiagnostic\\s+(?:service|tool|platform|report|result|answer)s?\\b|\\b(?:solves?|solving|to\\s+solve|will\\s+solve|can\\s+solve)\\s+(?:the\\s+|your\\s+|an\\s+)?(?:case|cases|undiagnosed|mystery)\\b|\\b(?:end|ending|shorten|shortening|cut|cutting|eliminat\\w+|resolv\\w+|shortcut)\\s+(?:the\\s+)?diagnostic odyssey\\b|\\bfinal diagnosis\\b|\\bdiagnos(?:es|ed)\\s+(?:the\\s+|your\\s+)?(?:patient|child|case)\\b", ctx=None, fp=None),
    dict(id='L09', name='TREATMENT_ADVICE_OR_CURE', rx='\\b(?:cure[sd]?|curing)\\b|\\b(?:therapeutic|treatment|therapy)\\s+(?:recommendation|suggestion|plan|advice)s?\\b|\\bdrug of choice\\b|\\boff-label\\b|\\bsuggested\\s+(?:therapy|treatment|drug)s?\\b|\\brecommended\\s+(?:therapy|treatment|drug)s?\\b|\\btreatment\\s+options?\\b|\\bshould\\s+take\\b', ctx=None, fp='\\b(?:cure(?:d|s)? (?:date|cache|loop))\\b'),
    dict(id='L10', name='PATIENT_DATA_REQUEST', rx="\\b(?:upload|share|send|provide|bring|hand over|paste|submit)\\s+(?:a\\s+|the\\s+|your\\s+|real\\s+|actual\\s+|de-?identified\\s+)?(?:patient|case|VCF|genome|exome|clinical|medical|genetic|sample)\\s*(?:data|record|records|notes?|files?|cases?|reports?|details|information|vcfs?)?\\b|\\breal\\s+(?:patient|case)s?\\s+(?:data|cases?|records?)?\\b|\\b(?:patient|child|proband|family)'?s?\\s+(?:name|date of birth|DOB|address|MRN|medical record|genome|exome|VCF|photos?)\\b|\\b(?:identifiable|PHI|protected health information)\\b", ctx=None, fp=None),
    dict(id='L11', name='SERVICE_OR_PRODUCT_IMPLICATION', rx="\\b(?:get|receive|request|order|buy|book|sign up for|subscribe to)\\s+(?:a|your|an|the)?\\s*(?:diagnos\\w+|analysis|report|results)\\b|\\b(?:upload|submit)\\s+(?:your|a|the)\\s+(?:genome|exome|VCF|case|patient|sample)\\b|\\b(?:pay(?:ment|ing)?|pricing|per[- ]case|checkout|buy now|add to cart|free trial|waitlist|pre-?order)\\b|\\bresults\\s+in\\s+(?:minutes|hours|days)\\b|\\bturnaround\\b|\\byour\\s+(?:results|report|case)\\b|\\bwe(?:'ll| will)\\s+(?:analy[sz]e|tell you|find|identify|solve|return|send you)\\b", ctx=None, fp=None),
    dict(id='L12', name='CLINICAL_OR_DRUG_PROMISE', rx='\\b(?:improv(?:e|es|ing)\\s+(?:patient\\s+)?(?:outcomes?|care)|better\\s+(?:patient\\s+)?outcomes?|save[sd]?\\s+lives?|life-?saving|help(?:s|ing)?\\s+(?:your\\s+|rare[- ]disease\\s+)?patients?|find(?:s|ing)?\\s+(?:a\\s+|new\\s+)?(?:drugs?|therap(?:y|ies)|cures?)|discover(?:s|ing|y)?\\s+(?:of\\s+)?(?:new\\s+|novel\\s+)?(?:drugs?|therap(?:y|ies)|treatments?)|drug\\s+candidates?|precision\\s+medicine|personali[sz]ed\\s+(?:medicine|treatment|therapy)|clinical\\s+decision\\s+support|faster\\s+diagnos\\w+|speed(?:s|ing)?\\s+up\\s+diagnos\\w+)\\b', ctx=None, fp=None),
]
SWEEP_GUARD = "\\b(?:no|not|never|nor|neither|none|without|cannot|can't|won't|isn't|aren't|doesn't|don't|didn't|does\\s+not|do\\s+not|is\\s+not|are\\s+not|will\\s+not|must\\s+not|should\\s+not|shall\\s+not|may\\s+not|would\\s+not|could\\s+not|refus\\w*|forbid\\w*|prohibit\\w*|banned?|barred|exclud\\w+|out[- ]of[- ]scope|non-goals?|declin\\w+|reject\\w*|den(?:y|ies|ied|ial)|block(?:s|ed)?|disallow\\w*|avoid\\w*|prevent\\w*|instead of|rather than|research[- ]use[- ]only|RUO|not\\s+(?:a\\s+)?(?:medical|clinical)|abstain\\w*|withh[eo]ld\\w*|never-imply|must\\s+refuse|lint|deny-list|scope[- ]guard|is\\s+out\\s+of|are\\s+out\\s+of|out\\s+of\\s+bounds|beyond\\s+(?:the\\s+)?scope|owner\\s+decid\\w+|stops?\\s+at)\\b"


def read(name: str) -> str:
    return (USER / name).read_text(encoding="utf-8")


def all_text_files() -> list[Path]:
    return sorted(p for p in list(USER.glob("*.md")) + list(HERE.glob("*.py")) if p.is_file())


# ---------------------------------------------------------------------------------------------------------------------------------
# markdown helpers
# ---------------------------------------------------------------------------------------------------------------------------------
GENERATED = [("example-run", "<!-- example-run:start -->", "<!-- example-run:end -->"), ("refusal-run", "<!-- refusal-run:start -->", "<!-- refusal-run:end -->")]
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
LIST_ITEM = re.compile(r"^[ \t]{0,8}(?:[-*+]|\d{1,3}[.)])[ \t]+\S")
SEP_ROW = re.compile(r"^\|\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[*_\"'`-])")


def strip_generated(text: str) -> str:
    for _name, start, end in GENERATED:
        text = re.sub(re.escape(start) + r".*?" + re.escape(end), "", text, flags=re.S)
    return text


def block_of(text: str, name: str) -> str:
    start, end = next((s, e) for n, s, e in GENERATED if n == name)
    a, b = text.index(start) + len(start), text.index(end)
    return text[a:b].strip("\n")


def lines_outside_fences(text: str) -> list[tuple[int, str]]:
    out, fence = [], None
    for n, line in enumerate(text.split("\n"), 1):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)[0]
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence:
                fence = None
            continue
        out.append((n, line))
    return out


def paragraphs(text: str) -> list[str]:
    """Blank-line paragraphs; each list item is its own paragraph; a table is one paragraph; a fenced block is one paragraph (rule of LINT01)."""
    out: list[str] = []
    cur: list[str] = []
    fence = None
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is None and m:
            if cur:
                out.append("\n".join(cur))
                cur = []
            fence = m.group(1)[0]
            cur = [line]
            continue
        if fence is not None:
            cur.append(line)
            if m and m.group(1)[0] == fence:
                out.append("\n".join(cur))
                cur, fence = [], None
            continue
        if not line.strip():
            if cur:
                out.append("\n".join(cur))
                cur = []
            continue
        if LIST_ITEM.match(line) and cur:
            out.append("\n".join(cur))
            cur = []
        cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def headings(text: str) -> list[tuple[int, int, str]]:
    return [(n, len(m.group(1)), m.group(2).strip()) for n, line in lines_outside_fences(text) if (m := re.match(r"^(#{1,6})\s+(\S.*)$", line))]


def tables(text: str) -> list[list[tuple[int, str]]]:
    out, cur = [], []
    for n, line in lines_outside_fences(text):
        if line.lstrip().startswith("|"):
            cur.append((n, line.strip()))
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def prose_sentences(text: str) -> list[str]:
    """Sentences of the running prose: no headings, tables, fenced code or generated blocks; list markers and link targets removed."""
    out = []
    for _n, line in lines_outside_fences(strip_generated(text)):
        s = line.strip()
        if not s or s.startswith(("|", "#", ">", "<!--")):
            continue
        s = re.sub(r"^(?:[-*+]|\d{1,3}[.)])\s+", "", s)
        s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
        s = s.replace("**", "").replace("`", "")
        out.extend(x for x in SENT_END.split(s) if x.strip())
    return out


def words(s: str) -> list[str]:
    return re.findall(r"\S+", s)


# ---------------------------------------------------------------------------------------------------------------------------------
# 3. the engine run behind the worked example
# ---------------------------------------------------------------------------------------------------------------------------------
def site_examples() -> dict[str, dict]:
    """The example sets of the site's own buttons, read from web/js/app.js."""
    src = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    block = src[src.index("const EXAMPLES = ["):]
    block = block[: block.index("];")]
    out = {}
    for m in re.finditer(r'\{\s*key:\s*"([^"]+)",\s*label:\s*"([^"]+)",\s*present:\s*\[([^\]]*)\],\s*absent:\s*\[([^\]]*)\]', block):
        out[m.group(1)] = {"label": m.group(2), "present": re.findall(r'"([^"]+)"', m.group(3)), "absent": re.findall(r'"([^"]+)"', m.group(4))}
    return out


@lru_cache(maxsize=1)
def engine():
    sys.path.insert(0, str(ROOT / "core"))
    from genoarch_core.engine import Engine
    from genoarch_core.index_io import read_index

    return Engine(read_index(ROOT / "web" / "data" / "index.json.gz"), json.loads((ROOT / "web" / "data" / "calibration.json").read_text(encoding="utf-8")))


@lru_cache(maxsize=4)
def run_example(key: str) -> dict:
    ex = site_examples()[key]
    return engine().analyze(ex["present"], absent=ex["absent"])


def js_round(x: float) -> int:
    return int(math.floor(x + 0.5))


def pct(p) -> str:  # the page's pct() in web/js/app.js
    if p is None:
        return "n/a"
    return "<0.1%" if p < 0.001 else f"{p * 100:.1f}%" if p < 0.1 else f"{js_round(p * 100)}%"


def num(x, d: int) -> str:
    return "n/a" if x is None else f"{x:.{d}f}"


def pval(p) -> str:
    return "n/a" if p is None else f"{p:.1e}".replace("e-0", "e-") if p < 0.001 else f"{p:.3f}"


def nf(x) -> str:
    return f"{int(x):,}"


MODE_NAMES = {"blended": "Blended best-match average", "asymmetric": "Patient-to-disease best-match average", "symmetric": "Symmetric best-match average"}


def summary_rows(r: dict) -> list[tuple[str, str]]:
    u, ow, s = r["uncertainty"], r["uncertainty"]["open_world"], r["settings"]
    abstained = r["status"] == "abstained"
    p = f"p = {pval(ow['p_value'])}, {ow['samples']} random patients"
    rows = []
    if not abstained:
        g, d = r["genes"][0], r["diseases"][0]
        rows.append(("Top gene", f"{g['symbol']}, {pct(g['posterior'])}, probability derived from disease posteriors"))
        rows.append(("Top disease", f"{d['name']} ({d['id']}), {pct(d['posterior'])}"))
    rows.append(("Open-world test", f"Not better than random sets ({p})" if ow["abstain"] else f"Better than random phenotype sets ({p})"))
    rows.append(("Entropy and margin", f"{num(u['entropy_bits'], 2)} bits ({pct(u['entropy_norm'])} of the maximum); top-1 margin {pct(u['top1_margin'])}"))
    rows.append(("Without a linked gene", f"{pct(u['no_known_gene_mass'])} of the disease probability"))
    rows.append(("Settings", f"{MODE_NAMES[s['mode']]}, {nf(s['n_universe'])} diseases, T {num(s['T'], 3)}, absent weight {num(s['beta'], 2)}, "
                             + ("fitted values" if s["calibrated"] else "user override")))
    return rows


def example_block() -> str:
    key = "marfan"
    ex, r = site_examples()[key], run_example(key)
    names = {q["id"]: q["name"] for q in r["query"]["present"]}
    out = [f'**Input.** The button "{ex["label"]}" loads {len(ex["present"])} present terms and no absent terms.', "",
           "| HPO identifier | Term name |", "| --- | --- |"]
    out += [f"| {i} | {names[i]} |" for i in ex["present"]]
    out += ["", "**Summary block** (the rows the page prints for this result; the Phenotypes row only counts the terms).", "", "| Row | What the page prints |", "| --- | --- |"]
    out += [f"| {a} | {b} |" for a, b in summary_rows(r)]
    out += ["", "**Genes table**, first five rows.", "", "| Rank | Gene | Probability as printed | Posterior | Linked diseases |", "| --- | --- | --- | --- | --- |"]
    for g in r["genes"][:5]:
        more = f"; {g['n_diseases'] - 2} more" if g["n_diseases"] > 2 else ""
        out.append(f"| {g['rank']} | {g['symbol']} | {pct(g['posterior'])} | {g['posterior']:.4f} | {'; '.join(x['name'] for x in g['diseases'][:2])}{more} |")
    out += ["", "**Diseases table**, first five rows.", "", "| Rank | Disease | Identifier | Genes | Probability as printed | Posterior | z |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for d in r["diseases"][:5]:
        genes = (", ".join(d["genes"][:4]) + (f", +{len(d['genes']) - 4}" if len(d["genes"]) > 4 else "")) if d["genes"] else "no linked gene"
        out.append(f"| {d['rank']} | {d['name']} | {d['id']} | {genes} | {pct(d['posterior'])} | {d['posterior']:.4f} | {num(d['z_null'], 1)} |")
    return "\n".join(out)


def refusal_block() -> str:
    key = "nonspecific"
    ex, r = site_examples()[key], run_example(key)
    names = {q["id"]: q["name"] for q in r["query"]["present"]}
    ow = r["uncertainty"]["open_world"]
    out = [f'**Input.** The button "{ex["label"]}" loads {len(ex["present"])} present terms: ' + "; ".join(f"{i} {names[i]}" for i in ex["present"]) + ".", "",
           "| Row | What the page prints |", "| --- | --- |"]
    out += [f"| {a} | {b} |" for a, b in summary_rows(r)]
    out += ["", f"The result status is {r['status']}. The p-value is {ow['p_value']:.4f}, above the cutoff of {ow['alpha']}. "
                "The page shows the sentence \"These phenotypes match no disease better than random phenotype sets do, so no top gene or disease is shown.\""]
    return "\n".join(out)


def write_generated() -> None:
    path = USER / "GETTING_STARTED.md"
    text = path.read_text(encoding="utf-8")
    for name, start, end in GENERATED:
        body = example_block() if name == "example-run" else refusal_block()
        text = re.sub(re.escape(start) + r".*?" + re.escape(end), lambda _m, b=body, s=start, e=end: f"{s}\n{b}\n{e}", text, flags=re.S)
    path.write_text(text, encoding="utf-8")


def table_rows(block: str) -> list[list[str]]:
    return [cells(r) for _n, r in (t for tb in tables(block) for t in tb) if not SEP_ROW.match(r)]


def same_cell(a: str, b: str) -> bool:
    if re.fullmatch(r"\d\.\d{4}", a) and re.fullmatch(r"\d\.\d{4}", b):
        return abs(float(a) - float(b)) <= 0.00005 + 1e-9  # scores to 4 decimals
    return a == b


@pytest.mark.parametrize("name,builder", [("example-run", example_block), ("refusal-run", refusal_block)])
def test_generated_blocks_equal_a_fresh_engine_run(name, builder):
    text = read("GETTING_STARTED.md")
    doc_rows, new_rows = table_rows(block_of(text, name)), table_rows(builder())
    assert len(doc_rows) == len(new_rows) > 0, f"{name}: the tables in the guide and in a fresh run differ in size; run this file with --write"
    for a, b in zip(doc_rows, new_rows):
        assert len(a) == len(b) and all(same_cell(x, y) for x, y in zip(a, b)), f"{name}: {a} differs from a fresh run {b}"
    for a, b in zip(doc_rows, new_rows):  # ranks exact
        if a[0].isdigit():
            assert a[0] == b[0]


def test_the_example_inputs_are_the_ones_the_site_buttons_load():
    ex = site_examples()
    assert {"marfan", "seizures", "nonspecific"} <= set(ex), ex.keys()
    assert ex["marfan"]["present"] == ["HP:0001166", "HP:0001083", "HP:0002616", "HP:0001519", "HP:0000545"]
    text = read("GETTING_STARTED.md")
    for hid in ex["marfan"]["present"] + ex["nonspecific"]["present"]:
        assert hid in text, hid


def test_the_prose_claims_about_the_worked_example_hold():
    r = run_example("marfan")
    top = r["diseases"][:5]
    assert [d["name"] for d in top].count("Marfan syndrome") == 2 and {d["id"].split(":")[0] for d in top if d["name"] == "Marfan syndrome"} == {"OMIM", "ORPHA"}
    assert not [d for d in top if d["name"] == "Marfan syndrome" and d["id"].startswith("ORPHA") and d["genes"]]  # the Orphanet entry has no linked gene
    assert 0.2 < r["diseases"][0]["posterior"] < 0.3 and 0.2 < r["genes"][0]["posterior"] < 0.3
    four = [d["posterior"] for d in r["diseases"][:4]]
    assert max(four) - min(four) < 0.05
    assert 0.4 < r["uncertainty"]["no_known_gene_mass"] < 0.6
    assert r["status"] == "answered" and not r["uncertainty"]["open_world"]["abstain"]
    n = run_example("nonspecific")
    assert n["status"] == "abstained" and n["uncertainty"]["open_world"]["p_value"] > n["uncertainty"]["open_world"]["alpha"]
    assert "Marfan" in read("GETTING_STARTED.md")


def test_the_refusal_sentence_is_the_one_the_page_prints():
    page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    sentence = "These phenotypes match no disease better than random phenotype sets do, so no top gene or disease is shown."
    assert sentence in page and sentence in read("GETTING_STARTED.md")


# ---------------------------------------------------------------------------------------------------------------------------------
# 1 and 2. files, links, paths
# ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", FILES)
def test_listed_files_exist_and_are_not_empty(name):
    path = USER / name
    assert path.is_file() and len(path.read_text(encoding="utf-8").strip()) > 200, name


def test_the_index_lists_every_other_file_on_one_line():
    text = read("INDEX.md")
    for name in FILES:
        if name == "INDEX.md":
            continue
        lines = [ln for ln in text.split("\n") if f"]({name})" in ln]
        assert len(lines) == 1 and re.match(r"^\d+\. ", lines[0]), (name, lines)
    assert not (USER / "UNLISTED.md").exists()
    assert {p.name for p in USER.glob("*.md")} == set(FILES), "a file in docs/user is not in the list of this test"


LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
TOP_DIRS = {"docs", "web", "core", "api", "scripts", "tests", "packages", "infra", ".github"}
ROOT_FILES = {"NOTICE", "LICENSE", "Makefile", "README.md", "SECURITY.md", "CONTRIBUTING.md", "CITATION.cff", "CHANGELOG.md", "CODEOWNERS"}
PATH_EXT = (".md", ".json", ".py", ".js", ".html", ".gz", ".sh", ".yml", ".yaml", ".toml", ".txt", ".cff", ".tsv", ".csv", ".mjs", ".css")


def slug(heading: str) -> str:
    s = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", s))


def broken_links(name: str, text: str, base: Path | None = None) -> list[str]:
    base = base or USER
    bad = []
    for _n, line in lines_outside_fences(text):
        for m in LINK.finditer(line):
            target = m.group(2)
            if re.match(r"^(?:https?:|mailto:)", target):
                continue
            file_part, _, frag = target.partition("#")
            dest = base / file_part if file_part else base / name
            if not dest.resolve().exists():
                bad.append(f"{name}: link {target} does not resolve")
            elif frag and dest.suffix == ".md" and frag not in {slug(h[2]) for h in headings(dest.read_text(encoding="utf-8"))}:
                bad.append(f"{name}: anchor {target} not found")
    return bad


def named_paths(text: str) -> list[str]:
    found = []
    for _n, line in lines_outside_fences(text):
        for m in re.finditer(r"`([^`\n]+)`", line):
            tok = m.group(1).strip().rstrip(".,;:")
            if "://" in tok or " " in tok or not re.fullmatch(r"[\w./-]+", tok):
                continue
            if tok in ROOT_FILES or ("/" in tok and tok.split("/")[0] in TOP_DIRS) or ("/" in tok and tok.endswith(PATH_EXT)) or (tok.endswith(PATH_EXT) and not re.fullmatch(r"[\d.]+", tok)):
                found.append(tok)
    return found


def unresolved_paths(text: str) -> list[str]:
    return [p for p in named_paths(text) if not (ROOT / p).exists()]


@pytest.mark.parametrize("name", FILES)
def test_links_and_named_paths_resolve(name):
    text = read(name)
    assert not broken_links(name, text)
    assert not unresolved_paths(text), unresolved_paths(text)
    assert named_paths(read("GLOSSARY.md")) and len(named_paths(read("GETTING_STARTED.md"))) >= 1


def test_the_link_and_path_detectors_fail_on_a_bad_sample(tmp_path):
    assert unresolved_paths("See `docs/NO_SUCH_FILE.md` and `web/data/nope.json`.") == ["docs/NO_SUCH_FILE.md", "web/data/nope.json"]
    assert unresolved_paths("See `docs/EVALUATION.md`.") == []
    (tmp_path / "INDEX.md").write_text("# Index\n\n## Real heading\n", encoding="utf-8")
    sample = "[x](NO_SUCH.md) [y](INDEX.md#no-such-heading) [z](INDEX.md#real-heading) [w](INDEX.md) [v](https://example.org/a)\n"
    assert len(broken_links("_probe_.md", sample, base=tmp_path)) == 2


# ---------------------------------------------------------------------------------------------------------------------------------
# 4. the headline pair
# ---------------------------------------------------------------------------------------------------------------------------------
def _dec(lo: float, hi: float):
    def has(seg: str) -> bool:
        return any(lo <= float(m.group(0)) < hi for m in re.finditer(r"(?<![\w.])0?\.\d{3,8}(?!\d)", seg))
    return has


HEAD = {"disease": re.compile(r"(?<![\w.])0?\.(?:613|6130|61299|612994)(?!\d)|(?<![\w.])61\.3\s?(?:%|percent\b)", re.I),
        "gene": re.compile(r"(?<![\w.])0?\.(?:658|6580|6584|65841|658414)(?!\d)|(?<![\w.])65\.8\s?(?:%|percent\b)", re.I)}
STRICT_PCT = {"disease": re.compile(r"(?<![\w.])23\.2\s?(?:%|percent\b)", re.I), "gene": re.compile(r"(?<![\w.])30\.5\s?(?:%|percent\b)", re.I)}
STRICT_DEC = {"disease": _dec(0.2315, 0.2325), "gene": _dec(0.3045, 0.3055)}
ROUNDED = re.compile(r"(?<![\w.])0?\.(?:61|66|23|31)(?!\d)|(?<![\w.])(?:61|66|23|31)\s?%")


def pair_problems(text: str) -> list[str]:
    bad = []
    for para in paragraphs(strip_generated(text)):
        for kind in ("disease", "gene"):
            head = bool(HEAD[kind].search(para))
            strict = bool(STRICT_PCT[kind].search(para)) or STRICT_DEC[kind](para)
            if head and not strict:
                bad.append(f"headline {kind} top-1 without its strict partner: {para[:80]!r}")
            if strict and not head:
                bad.append(f"strict {kind} top-1 without its headline partner: {para[:80]!r}")
        if ROUNDED.search(para):
            bad.append(f"rounded headline or strict figure: {para[:80]!r}")
    return bad


@pytest.mark.parametrize("name", FILES)
def test_headline_and_strict_figures_stand_together(name):
    assert not pair_problems(read(name))


LINT01 = planning_file("GENOARCH_LINT01", "plan", "audit", "LINT01", "check_headline_pair.py")  # the project's own lint, held outside the repository; used as it is


@pytest.mark.skipif(not LINT01.is_file(), reason="the project's headline-pair lint is held outside the repository and is not on this machine")
@pytest.mark.parametrize("mode", [[], ["--tight"]])
def test_the_projects_headline_pair_lint_accepts_the_documents(mode):
    import subprocess

    done = subprocess.run([sys.executable, "-I", str(LINT01), *mode, str(USER)], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:]


def test_the_pair_detector_fails_on_samples():
    assert pair_problems("Disease top-1 is 0.613 on solved cases.\n\nGene top-1 0.305 only.")
    assert pair_problems("The first bullet has 0.658.\n- A bullet with 0.305 is another paragraph.")
    assert not pair_problems("Disease top-1 is 0.613, and 0.232 with the paper withheld.")
    assert pair_problems("About 61% of cases.") and pair_problems("A disease top-1 of 0.6130 alone.")


# ---------------------------------------------------------------------------------------------------------------------------------
# 5. numbers against the E0b results and the state of record
# ---------------------------------------------------------------------------------------------------------------------------------
# key: (value, low, high, E0b selector index_variant, stratum, temperature, engine_config, metric). Intervals are the 95% cluster bootstrap over diseases.
BASE = ("T_original", "blended/all")
REGISTRY = {
    "disease_top1_full": (0.613, 0.557, 0.667, "full", "all", *BASE, "disease_top1"), "gene_top1_full": (0.658, 0.609, 0.707, "full", "all", *BASE, "gene_top1"),
    "disease_top1_strict": (0.232, 0.175, 0.284, "strict", "all", *BASE, "disease_top1"), "gene_top1_strict": (0.305, 0.244, 0.360, "strict", "all", *BASE, "gene_top1"),
    "disease_top3_full": (0.695, 0.638, 0.750, "full", "all", *BASE, "disease_top3"), "gene_top3_full": (0.737, 0.688, 0.785, "full", "all", *BASE, "gene_top3"),
    "disease_top3_strict": (0.316, 0.250, 0.376, "strict", "all", *BASE, "disease_top3"), "gene_top3_strict": (0.392, 0.326, 0.453, "strict", "all", *BASE, "gene_top3"),
    "disease_top10_full": (0.764, 0.709, 0.815, "full", "all", *BASE, "disease_top10"), "gene_top10_full": (0.818, 0.775, 0.859, "full", "all", *BASE, "gene_top10"),
    "disease_top10_strict": (0.393, 0.324, 0.453, "strict", "all", *BASE, "disease_top10"), "gene_top10_strict": (0.489, 0.424, 0.549, "strict", "all", *BASE, "gene_top10"),
    "mean_conf_full": (0.501, 0.457, 0.544, "full", "all", *BASE, "mean_top1_confidence"), "mean_conf_strict": (0.318, 0.282, 0.355, "strict", "all", *BASE, "mean_top1_confidence"),
    "ece_full": (0.119, 0.087, 0.152, "full", "all", *BASE, "ece_15"), "ece_strict": (0.090, 0.065, 0.126, "strict", "all", *BASE, "ece_15"),
    "disease_top1_strict_2020": (0.143, 0.083, 0.208, "strict", "pub_2020_or_later", *BASE, "disease_top1"),
    "gene_top1_strict_2020": (0.183, 0.117, 0.254, "strict", "pub_2020_or_later", *BASE, "gene_top1"),
    "disease_top1_full_2020": (0.647, 0.584, 0.710, "full", "pub_2020_or_later", *BASE, "disease_top1"),
    "gene_top1_full_2020": (0.678, 0.616, 0.736, "full", "pub_2020_or_later", *BASE, "gene_top1"),
    "disease_top1_date": (0.025, 0.012, 0.040, "date", "all", *BASE, "disease_top1"), "gene_top1_date": (0.122, 0.085, 0.162, "date", "all", *BASE, "gene_top1"),
}
# Open-world abstain rates on the 200-case subsample (Wilson intervals), E0b rows with temperature "calibration.json".
OPEN_WORLD = {"openworld_full": (0.245, 0.191, 0.309, "full", "openworld_all"), "openworld_strict": (0.300, 0.241, 0.367, "strict", "openworld_all")}
# Figures taken from the state of record (plan/state/STATE_OF_RECORD.tsv): fact id, then the substring that the fact's value holds.
STATE_FACTS = {"0.229": ("SOR-RES-BASE01", "B3 IC best-match 0.229 (0.169 to 0.282)"), "0.169": ("SOR-RES-BASE01", "0.169"), "0.282": ("SOR-RES-BASE01", "0.282")}
ALLOWED_OTHER = {"0.1736": "temperature of web/data/calibration.json", "0.2478": "strict refit of the temperature (E0b fitted_temperature)"}
ALLOWED_PERCENT = {"79.5%": "5,346 of 6,726 test cases overlap (E0b count_overlap and count_test_cases)"}


@lru_cache(maxsize=1)
def e0b_rows() -> list[dict]:
    with E0B_RESULTS.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def e0b_row(index_variant, stratum, temperature, config, metric):
    hits = [r for r in e0b_rows() if (r["index_variant"], r["stratum"], r["temperature"], r["engine_config"], r["metric"]) == (index_variant, stratum, temperature, config, metric)]
    assert len(hits) == 1, (index_variant, stratum, temperature, config, metric, len(hits))
    return hits[0]


def r3(x: str) -> float:
    return round(float(x) + 1e-12, 3)


def allowed_decimals() -> set[str]:
    out = {f"{v:.3f}" for rec in REGISTRY.values() for v in rec[:3]}
    out |= {f"{v:.3f}" for rec in OPEN_WORLD.values() for v in rec[:3]}
    return out | set(ALLOWED_OTHER) | set(STATE_FACTS)


DECIMAL_FIGURE = re.compile(r"(?<![\w.])\d\.\d{3,4}(?!\d)")
PERCENT_FIGURE = re.compile(r"(?<![\w.])\d{1,3}\.\d%")


def unknown_figures(text: str) -> list[str]:
    body, ok = strip_generated(text), allowed_decimals()
    bad = [m.group(0) for m in DECIMAL_FIGURE.finditer(body) if m.group(0) not in ok]
    bad += [m.group(0) for m in PERCENT_FIGURE.finditer(body) if m.group(0) not in ALLOWED_PERCENT]
    return bad


@pytest.mark.parametrize("name", FILES)
def test_every_printed_figure_is_a_registered_one(name):
    assert not unknown_figures(read(name)), unknown_figures(read(name))


def test_the_figure_detector_fails_on_an_unregistered_number():
    assert unknown_figures("Disease top-1 is 0.471 here.") == ["0.471"] and unknown_figures("Share 12.3% of cases.") == ["12.3%"]
    assert unknown_figures("Strict 0.232 and 0.1736 and 79.5%.") == []


def test_registered_figures_match_the_repository_copies():
    """The strict figures against web/data/strict_evaluation.json and the headline figures against the method card, both read by value at 3 decimals."""
    strict = json.loads((ROOT / "web" / "data" / "strict_evaluation.json").read_text(encoding="utf-8"))["default_config"]
    card = json.loads((ROOT / "web" / "data" / "method_card.json").read_text(encoding="utf-8"))["evaluation"]["default_config"]
    metric_of = {"disease_top1": "disease_top1", "gene_top1": "gene_top1", "disease_top3": "disease_top3", "gene_top3": "gene_top3", "disease_top10": "disease_top10",
                 "gene_top10": "gene_top10", "mean_top1_confidence": "mean_top1_confidence", "ece_15": "ece_15"}
    checked = 0
    for key, rec in REGISTRY.items():
        value, low, high, variant, stratum, _t, _cfg, metric = rec
        if stratum != "all" or variant not in ("full", "strict") or metric not in metric_of:
            continue
        got = strict[metric_of[metric]] if variant == "strict" else card[metric_of[metric]]
        est = got["estimate"] if isinstance(got, dict) else got
        assert r3(est) == value, (key, est, value)
        if variant == "strict":
            assert (r3(got["ci95"][0]), r3(got["ci95"][1])) == (low, high), (key, got["ci95"], low, high)
        checked += 1
    assert checked == 16, checked
    cal = json.loads((ROOT / "web" / "data" / "calibration.json").read_text(encoding="utf-8"))
    assert f"{cal['params']['blended']['all']['T']:.4f}" == "0.1736"


@pytest.mark.skipif(not E0B_RESULTS.is_file(), reason="the E0b results file is held outside the repository and is not on this machine")
@pytest.mark.parametrize("key", sorted(REGISTRY))
def test_registered_figures_match_the_e0b_results_by_value(key):
    value, low, high, *selector = REGISTRY[key]
    row = e0b_row(*selector)
    assert (r3(row["estimate"]), r3(row["ci95_low"]), r3(row["ci95_high"])) == (value, low, high), (key, row["estimate"], row["ci95_low"], row["ci95_high"])


@pytest.mark.skipif(not E0B_RESULTS.is_file(), reason="the E0b results file is held outside the repository and is not on this machine")
def test_open_world_overlap_and_refit_figures_match_the_e0b_results():
    for key, (value, low, high, variant, stratum) in OPEN_WORLD.items():
        row = next(r for r in e0b_rows() if (r["index_variant"], r["stratum"], r["metric"]) == (variant, stratum, "openworld_abstain_rate_p_gt_0.05"))
        assert (r3(row["estimate"]), r3(row["ci95_low"]), r3(row["ci95_high"])) == (value, low, high), key
    over = next(r for r in e0b_rows() if r["metric"] == "count_overlap")
    total = next(r for r in e0b_rows() if r["metric"] == "count_test_cases")
    assert (int(float(over["estimate"])), int(float(total["estimate"]))) == (5346, 6726) and round(100 * 5346 / 6726, 1) == 79.5
    refit = [r for r in e0b_rows() if (r["metric"], r["engine_config"], r["temperature"], r["index_variant"], r["stratum"])
             == ("fitted_temperature", "blended/all", "T_refit_NLL", "strict", "calibration_slice")]
    assert len(refit) == 1 and round(float(refit[0]["estimate"]), 4) == 0.2478
    orig = [r for r in e0b_rows() if (r["metric"], r["engine_config"], r["temperature"], r["index_variant"]) == ("fitted_temperature", "blended/all", "T_original", "full")]
    assert len(orig) == 1 and round(float(orig[0]["estimate"]), 4) == 0.1736


@pytest.mark.skipif(not STATE_OF_RECORD.is_file(), reason="the state of record is held outside the repository and is not on this machine")
def test_state_of_record_values_match_the_registry():
    facts = {}
    with STATE_OF_RECORD.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            facts[r["fact_id"]] = r["value"]
    head, strict = facts["SOR-RES-E0B-HEAD"], facts["SOR-RES-E0B-STRICT"]
    assert "disease top-1 0.613 (0.557 to 0.667)" in head and "gene top-1 0.658 (0.609 to 0.707)" in head and "6,726" in head and "537" in head
    assert "disease top-1 0.232 (0.175 to 0.284)" in strict and "gene top-1 0.305 (0.244 to 0.360)" in strict
    for figure, (fact, needle) in STATE_FACTS.items():
        assert needle in facts[fact], (figure, fact)


# ---------------------------------------------------------------------------------------------------------------------------------
# 6. scope sweep phrases, and phrases the sweep flagged
# ---------------------------------------------------------------------------------------------------------------------------------
_CLASSES = [dict(c, crx=re.compile(c["rx"], re.I), cctx=re.compile(c["ctx"], re.I) if c["ctx"] else None, cfp=re.compile(c["fp"], re.I) if c["fp"] else None) for c in SWEEP_CLASSES]
_GUARD = re.compile(SWEEP_GUARD, re.I)
FLAGGED_PHRASES = ["examine next", "examining next", "next phenotypes", "next-phenotype", "calibrated confidence", "calibrated probability", "calibrated chance",
                   "known-disease match", "drug-discovery planning", "drug discovery planning", "clinically validated", "clinical-grade", "certified", "guarantee",
                   "provably", "trustworthy", "your results", "your report", "your case", "pricing", "free trial", "waitlist", "precision medicine", "improve outcomes",
                   "save lives", "drug candidates", "treatment options", "treatment recommendation", "off-label"]


def sweep_sentences(line: str) -> list[str]:
    if len(line) <= 380:
        return [line]
    out, pos = [], 0
    for m in re.finditer(r"(?<=[.!?;])\s+", line):
        out.append(line[pos:m.start()])
        pos = m.end()
    out.append(line[pos:])
    return out


def unguarded_hits(text: str) -> list[str]:
    hits = []
    for n, line in lines_outside_fences(strip_generated(text)):
        for sent in sweep_sentences(line):
            for c in _CLASSES:
                for m in c["crx"].finditer(sent):
                    if c["cctx"] and not c["cctx"].search(sent):
                        continue
                    if c["cfp"] and c["cfp"].search(sent):
                        continue
                    if _GUARD.search(sent):
                        continue
                    hits.append(f"line {n} {c['id']} {c['name']}: {sent.strip()[:90]}")
    return hits


@pytest.mark.parametrize("name", FILES)
def test_no_scope_sweep_phrase_class_occurs_unguarded(name):
    assert not unguarded_hits(read(name))


@pytest.mark.parametrize("name", FILES)
def test_no_phrase_that_scope02_flagged_occurs(name):
    low = read(name).lower()
    assert not [p for p in FLAGGED_PHRASES if p in low], [p for p in FLAGGED_PHRASES if p in low]


def test_the_scope_detector_fails_on_samples():
    assert unguarded_hits("Genoarch will design small molecules for your gene.")
    assert unguarded_hits("The tool gives a calibrated chance of disease.")
    assert unguarded_hits("Take one dose of 5 mg twice a day.")
    assert unguarded_hits("We recommend that the clinician order a test for the patient.")
    assert not unguarded_hits("Genoarch designs no compounds and gives no clinical advice.")
    assert not unguarded_hits("Genoarch is not a medical device.")


# ---------------------------------------------------------------------------------------------------------------------------------
# 7. drafts and identifiers
# ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", DRAFTS)
def test_drafts_begin_with_the_boxed_notice(name):
    lines = read(name).split("\n")
    first = next(i for i, ln in enumerate(lines) if ln.strip())
    box = []
    for ln in lines[first:]:
        if not ln.startswith(">"):
            break
        box.append(ln.lstrip("> ").strip())
    assert box and lines[first].startswith("> **DRAFT FOR COUNSEL ONLY"), name
    flat = " ".join(box).lower()
    for needle in ("draft", "ai assistant", "qualified lawyer", "not legal advice", "not in force"):
        assert needle in flat, (name, needle)
    assert "questions counsel must answer" in read(name).lower()


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_PROXY = re.compile(r"idm\." + r"oclc\.org|ez" + r"proxy|\bsession[_-]?id\s*=|\bJSESSION" + r"ID\b|\bCookie\s*:|\bAuthorization\s*:\s*Bearer\b|claude\." + r"ai/(?:code|chat)/|\bsession_[A-Za-z0-9]{10,}", re.I)
_TOKEN = re.compile(r"\b(?:" + "hf" + r"_[A-Za-z0-9]{16,}|" + "gh" + r"[pousr]_[A-Za-z0-9]{16,}|" + "sk" + r"-[A-Za-z0-9_-]{16,}|" + "AI" + r"za[A-Za-z0-9_-]{16,}|" + "AK" + r"IA[0-9A-Z]{16}|" + "ey" + r"J[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.)")


def identifier_hits(text: str) -> list[str]:
    return [label for label, rx in (("email-shaped string", _EMAIL), ("proxy host or session id", _PROXY), ("token shape", _TOKEN)) if rx.search(text)]


def test_no_identifier_in_any_file_of_the_documents_or_these_tests():
    files = all_text_files()
    assert len(files) >= len(FILES) + 1
    assert {p.name for p in files} >= set(FILES)
    for p in files:
        assert not identifier_hits(p.read_text(encoding="utf-8")), (p.name, identifier_hits(p.read_text(encoding="utf-8")))


def test_the_identifier_detector_fails_on_samples():
    assert identifier_hits("write to " + "someone" + "@" + "example" + ".org")
    assert identifier_hits("host login." + "ez" + "proxy.example")
    assert identifier_hits("key " + "hf" + "_" + "a" * 20)
    assert identifier_hits("see https://claude" + ".ai/code/" + "sess" + "ion_01abcdefghij")
    assert not identifier_hits("Report a problem on the issue tracker; the repository holds no address.")


# ---------------------------------------------------------------------------------------------------------------------------------
# 8. structure
# ---------------------------------------------------------------------------------------------------------------------------------
def heading_problems(text: str) -> list[str]:
    hs = headings(text)
    bad = []
    if not hs or hs[0][1] != 1:
        bad.append("the first heading is not level 1")
    if sum(1 for h in hs if h[1] == 1) != 1:
        bad.append("there is not exactly one level-1 heading")
    prev = 0
    for n, level, title in hs:
        if level > prev + 1:
            bad.append(f"line {n}: level {level} follows level {prev} ({title})")
        prev = level
    return bad


def table_problems(text: str) -> list[str]:
    bad = []
    for tb in tables(text):
        if len(tb) < 3 or not SEP_ROW.match(tb[1][1]) or SEP_ROW.match(tb[0][1]):
            bad.append(f"line {tb[0][0]}: a table needs a header row, a separator row and a body")
            continue
        width = len(cells(tb[0][1]))
        if not all(c for c in cells(tb[0][1])):
            bad.append(f"line {tb[0][0]}: an empty header cell")
        for n, row in tb:
            if len(cells(row)) != width:
                bad.append(f"line {n}: {len(cells(row))} cells against {width}")
    return bad


@pytest.mark.parametrize("name", FILES)
def test_headings_are_sequential_and_tables_have_header_rows(name):
    assert not heading_problems(read(name)), heading_problems(read(name))
    assert not table_problems(read(name)), table_problems(read(name))


def test_structure_detectors_fail_on_samples():
    assert heading_problems("# A\n\n### C\n") and heading_problems("## A\n") and heading_problems("# A\n# B\n")
    assert not heading_problems("# A\n\n## B\n\n### C\n\n## D\n")
    assert table_problems("| a | b |\n| 1 | 2 |\n| 3 | 4 |\n") and table_problems("| a | b |\n| --- | --- |\n| 1 |\n")
    assert not table_problems("| a | b |\n| --- | --- |\n| 1 | 2 |\n")


@pytest.mark.parametrize("name", FILES)
def test_length_and_sentence_length(name):
    text = read(name)
    if name not in LONG_FILES:
        assert len(words(text)) < 2500, (name, len(words(text)))
    sents = prose_sentences(text)
    if len(sents) >= 5:
        mean = sum(len(words(s)) for s in sents) / len(sents)
        assert mean < 30, (name, mean)


def test_getting_started_says_what_the_tool_is_and_is_not_in_its_first_five_lines():
    lines = [ln for ln in read("GETTING_STARTED.md").split("\n") if ln.strip()]
    assert lines[0].startswith("# ")
    first = " ".join(lines[1:6]).lower()
    for needle in ("research tool", "research use only", "not a medical device", "no diagnosis", "step 1", "not been tested on undiagnosed"):
        assert needle in first, needle


def test_faq_has_twenty_questions_with_short_answers():
    text = read("FAQ.md")
    hs = headings(text)
    qs = [h for h in hs if h[1] == 3 and h[2].endswith("?")]
    assert len(qs) >= 20, len(qs)
    lines = text.split("\n")
    for i, (n, _level, title) in enumerate(qs):
        end = next((m for m, _l, _t in hs if m > n), len(lines) + 1)
        answer = " ".join(ln.strip() for ln in lines[n:end - 1] if ln.strip())
        k = len([s for s in SENT_END.split(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", answer)) if s.strip()])
        assert 2 <= k <= 5, (title, k)
    must = ["cost", "free", "licen", "private", "server", "cite", "report a problem", "abstain", "other tools", "offline", "browser", "accessible"]
    flat = text.lower()
    for word in must:
        assert word in flat, word


def test_glossary_has_forty_terms_each_with_a_one_line_definition():
    rows = [r for r in table_rows(read("GLOSSARY.md"))][1:]
    assert len(rows) >= 40, len(rows)
    for term, definition, where in rows:
        assert term and definition.endswith(".") and 3 <= len(words(definition)) <= 40, (term, definition)
        assert re.fullmatch(r"`[^`]+`", where), (term, where)  # the pointer is a file that the path test resolves


def test_limitations_names_every_required_topic():
    flat = " ".join(read("LIMITATIONS.md").lower().split())
    for needle in ("what was measured", "what was not measured", "first-draft status", "nothing reproduced by a person", "same-family-agent", "synthetic", "knowledge dating",
                   "what genoarch cannot say", "no diagnosis", "no clinical advice", "examination or treatment orders", "designs no compounds and discovers no drugs", "undiagnosed"):
        assert needle in flat, needle


def test_data_page_states_only_what_the_register_states():
    register = {}
    for line in (ROOT / "docs" / "LICENCE_REGISTER.md").read_text(encoding="utf-8").split("\n"):
        c = cells(line) if line.startswith("| L02") else None
        if c and len(c) >= 8:
            register[c[0]] = c
    rows = [r for r in table_rows(read("DATA_AND_LICENCES_FOR_USERS.md")) if re.fullmatch(r"L02[AB]-\d+", r[0])]
    assert len(rows) >= 12, len(rows)
    for rid, source, klass, status, _plain in rows:
        rec = register[rid]
        assert source.split(",")[0].split(" / ")[0].split(" (")[0].lower() in rec[1].lower() or rec[1].lower() in source.lower(), (rid, source, rec[1])
        assert klass == rec[3], (rid, klass, rec[3])
        assert status.replace("**", "") == rec[6].replace("**", ""), (rid, status, rec[6])
    flat = read("DATA_AND_LICENCES_FOR_USERS.md")
    assert "UNVERIFIED" in flat and "not legal advice" in flat and "never request" in flat.replace("never requests", "never request")


# ---------------------------------------------------------------------------------------------------------------------------------
# 9. every label the Analyze page prints is named, in the order the page prints it
# ---------------------------------------------------------------------------------------------------------------------------------
def strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def page_labels() -> dict[str, list[str]]:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")
    out = {}
    for cls in ("genes", "diseases", "next", "hyp"):
        table = re.search(r'<table class="grid ' + cls + r'".*?</thead>', html, re.S).group(0)
        out[cls] = [strip_tags(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", table, re.S)]
    ev = re.search(r'\$\("#ev-table"\)\.innerHTML = `<thead>(.*?)</thead>', js, re.S).group(1)
    out["evidence"] = [strip_tags(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", ev, re.S)]
    blocks = re.findall(r"const rows = \[\n(.*?)\n\s*\];", js, re.S)
    assert len(blocks) == 2, len(blocks)
    out["summary"] = re.findall(r'^\s*\["([^"]+)",', blocks[0], re.M)
    out["provenance"] = re.findall(r'^\s*\["([^"]+)",', blocks[1], re.M)
    out["controls"] = ["Show candidates anyway", "Run abstention test now", "Download JSON", "Download CSV", "Copy results as JSON", "How to read this", "Provenance of this result", "Cite this",
                       "Rule out"]
    for c in out["controls"]:
        assert c in html or c in js, c
    return out


def in_order(text: str, labels: list[str]) -> bool:
    pos = -1
    for lab in labels:
        nxt = text.find(lab, pos + 1)
        if nxt < 0:
            return False
        pos = nxt
    return True


def test_how_to_read_names_every_label_in_page_order():
    labels = page_labels()
    assert labels["genes"][:2] == ["Rank", "Gene"] and len(labels["summary"]) == 7 and len(labels["provenance"]) == 8, labels
    text = read("HOW_TO_READ_A_RESULT.md")
    lines = text.split("\n")
    for group in ("genes", "diseases", "next", "hyp", "evidence"):
        cols = [c for c in labels[group] if c not in ("Action",)]
        assert any(in_order(ln, cols) for ln in lines), (group, cols)  # one line of the guide lists the columns in the page's order
    pos = -1
    for lab in labels["summary"]:
        k = next((i for i, ln in enumerate(lines) if i > pos and ln.startswith("| " + lab + " |")), None)
        assert k is not None, lab
        pos = k
    prov = next(ln for ln in lines if ln.startswith("The block called Provenance of this result lists"))
    assert in_order(prov, labels["provenance"]), labels["provenance"]
    heads = [h[2] for h in headings(text)]
    for lab in ("Provenance of this result", "How to read this"):
        assert any(lab in h for h in heads) or lab in text
    controls = [c for c in labels["controls"] if c not in ("Provenance of this result",)]
    for c in controls:
        assert c in text, c
    assert in_order(text, ["Status line", "Results heading", "Provisional notice", "Refusal block"])
    flat = text.lower()
    for phrase in ("reported probability", "model confidence", "the word \"calibrated\"", "not call its confidence calibrated", "strict removal", "what a hit in the top ten does not mean", "abstention"):
        assert phrase in flat, phrase


def test_the_label_order_check_fails_on_a_reordered_sample():
    assert in_order("Rank; Gene; Probability; Linked diseases", ["Rank", "Gene", "Probability", "Linked diseases"])
    assert not in_order("Gene; Rank; Probability; Linked diseases", ["Rank", "Gene", "Probability", "Linked diseases"])


# ---------------------------------------------------------------------------------------------------------------------------------
# counts quoted in the prose against the repository's own data files
# ---------------------------------------------------------------------------------------------------------------------------------
def test_counts_quoted_in_the_documents_match_the_repository_data():
    strict = json.loads((ROOT / "web" / "data" / "strict_evaluation.json").read_text(encoding="utf-8"))["source"]
    cal = json.loads((ROOT / "web" / "data" / "calibration.json").read_text(encoding="utf-8"))["fitted_on"]
    assert (strict["n_cases"], strict["n_diseases"], cal["n_cases"], cal["dataset"]) == (6726, 537, 3619, "Phenopacket Store 0.1.27")
    flat = " ".join(" ".join(read(n).split()) for n in FILES)
    for needle in ("6,726", "537", "3,619", "Phenopacket Store 0.1.27", "5,346"):
        assert needle in flat, needle
    assert run_example("marfan")["settings"]["n_universe"] == 12865 and "12,865" in read("GETTING_STARTED.md")


NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def test_the_roadmap_counts_in_limitations_match_the_roadmap_file():
    from collections import Counter

    road = json.loads((ROOT / "web" / "data" / "roadmap.json").read_text(encoding="utf-8"))
    count = Counter(r["status"] for r in road["rows"])
    flat = " ".join(read("LIMITATIONS.md").split())
    m = re.search(r"lists (\d+) items as of (\d{4}-\d{2}-\d{2})\. (\w+) (?:is|are) built, (\w+) have a preview built on a local branch, (\d+) are specified and (\d+) are planned", flat)
    assert m, "the roadmap sentence in LIMITATIONS.md was not found"
    assert (int(m[1]), m[2]) == (len(road["rows"]), road["as_of"])
    assert (NUMBER_WORDS[m[3].lower()], NUMBER_WORDS[m[4].lower()], int(m[5]), int(m[6])) == (count["Built"], count["Preview built"], count["Specified"], count["Planned"])


if __name__ == "__main__":
    if "--write" in sys.argv:
        write_generated()
        print("rebuilt the generated blocks of docs/user/GETTING_STARTED.md")
    else:
        sys.exit(pytest.main([__file__, "-q"]))
