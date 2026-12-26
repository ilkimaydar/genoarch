#!/usr/bin/env python3
"""Build the static deliverables.

* web/data/method_card.json  method card for the Method page (same content as GET /method)
* dist/site/                 multi-file static site (GitHub Pages, any static host)
* dist/hf-space/             legacy: dist/site plus the Hugging Face Space README (sdk: static). Nothing publishes it any more: the
                             Space is to become the compute, model and data layer, not a second copy of the site (docs/ARCHITECTURE-HF.md)
* dist/genoarch.html         single self-contained page (index, calibration, method card, literature records and typefaces embedded);
                             its Roadmap links point to the public site because roadmap.html is not part of the single file

Usage: python scripts/build_static.py [--eval-summary <log-dir>/summary.json]

Typefaces: web/fonts/*.woff2 are linked relatively (../fonts/) in dist/site and dist/hf-space and embedded as base64 data
URIs in dist/genoarch.html together with the SIL Open Font License text from web/fonts/OFL.txt.

web/data/literature.json (built by scripts/build_literature_json.py) is copied with the rest of web/ and, when it exists, embedded in
dist/genoarch.html; without it the Literature page says "No records are loaded."

The reliability bins on the Method page come from web/data/eval_reliability.json. --eval-summary refreshes that file;
a build without it (CI) reuses the committed file when its key matches the calibration's default configuration.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from genoarch_core.engine import Engine  # noqa: E402
from genoarch_core.index_io import read_index  # noqa: E402
from genoarch_core.method_card import method_card  # noqa: E402

# Public address of the website, with the trailing slash. The single-file page has no neighbouring roadmap.html, so its Roadmap links are
# rewritten to this address. When the site moves to a custom domain, change this line together with README.md, docs/DEPLOY.md,
# web/sitemap.xml and pyproject.toml (docs/RELEASING.md lists them).
SITE_URL = "https://ilkimaydar.github.io/genoarch/"

HF_README = """---
title: Genoarch
colorFrom: gray
colorTo: gray
sdk: static
app_file: index.html
pinned: false
short_description: HPO gene and disease ranking with a model confidence
---

# Genoarch

Rank candidate diseases and genes for undiagnosed cases from HPO phenotype terms, with a model confidence, an
open-world (abstain) test, the terms that would most change the ranking (a research hypothesis) and gene-association
hypotheses. The analysis runs entirely in the browser on a compact index built from the HPO release {hpo}.

Research use only. Not a medical device. Not for diagnosis or treatment decisions.

Source: https://github.com/ilkimaydar/genoarch (the code is under the MIT licence; the data files are outside it,
and the terms of each source are in the NOTICE file there).
"""


FONT_URL = re.compile(r"""url\(\s*(["']?)\.\./fonts/([A-Za-z0-9._-]+\.woff2)\1\s*\)""")


def inline_json(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/").replace("<!--", "\\u003c!--")


def embed_fonts(css: str, fonts: Path) -> tuple[str, int]:
    """Swap the relative woff2 urls for base64 data URIs so dist/genoarch.html needs no other file.

    The SIL Open Font License text is kept in a comment in front of the rules (the license requires it to travel with copies).
    """
    def data_uri(m: re.Match) -> str:
        return "url(data:font/woff2;base64," + base64.b64encode((fonts / m.group(2)).read_bytes()).decode("ascii") + ")"

    out, n = FONT_URL.subn(data_uri, css)
    if "../fonts/" in out:
        raise SystemExit("a font url in css/app.css could not be embedded")
    if n:
        notice = (fonts / "OFL.txt").read_text().replace("*/", "* /")
        out = f"/* Typefaces embedded below: IBM Plex Sans and IBM Plex Mono.\n{notice}*/\n" + out
    return out, n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--web", default=str(ROOT / "web"))
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--eval-summary", default=None, help="summary.json of the evaluation run (adds reliability bins)")
    args = ap.parse_args()
    web, out = Path(args.web), Path(args.out)
    data = web / "data"
    cal = json.loads((data / "calibration.json").read_text())
    kb = read_index(data / "index.json.gz")
    strict_path = data / "strict_evaluation.json"  # optional; written by scripts/build_strict_evaluation.py from the E0b file
    card = method_card(Engine(kb, cal), strict=json.loads(strict_path.read_text()) if strict_path.exists() else None)
    key = f"{cal['default_mode']}/{cal['default_universe']}"
    saved = data / "eval_reliability.json"
    reliability = None
    if args.eval_summary and card.get("evaluation"):
        summary = json.loads(Path(args.eval_summary).read_text())
        reliability = summary["test_results"][key]["reliability_10"]
        saved.write_text(json.dumps({"key": key, "source": f"{args.eval_summary} test_results/{key}/reliability_10",
                                     "reliability_10": reliability}, indent=1) + "\n")
    elif saved.exists() and card.get("evaluation"):
        # CI builds without --eval-summary: use the committed bins, but only for the same default configuration.
        keep = json.loads(saved.read_text())
        if keep.get("key") == key:
            reliability = keep["reliability_10"]
    if reliability is not None:
        card["evaluation"]["reliability_10"] = reliability
    (data / "method_card.json").write_text(json.dumps(card, indent=1, ensure_ascii=False) + "\n")

    site = out / "site"
    if site.exists():
        shutil.rmtree(site)
    shutil.copytree(web, site)
    hf = out / "hf-space"
    if hf.exists():
        shutil.rmtree(hf)
    shutil.copytree(site, hf)
    (hf / "README.md").write_text(HF_README.format(hpo=kb.meta.get("ontology_version")))

    html = (web / "index.html").read_text()
    html, n_roadmap = re.subn(r'href="roadmap\.html"', f'href="{SITE_URL}roadmap.html"', html)
    if n_roadmap < 1:
        raise SystemExit("no link to roadmap.html found in index.html")
    html = html.replace('      <a href="structure.html">Structure viewer</a>\n', "")  # IMP20: the viewer is a separate page, not part of the single file
    html = html.replace('      <a href="models.html">Models and services</a>\n', "")  # IMP21: separate page, not in the single file
    html = html.replace('      <a href="board.html">Case board</a>\n', "")  # IMP35: separate page, not in the single file
    html = html.replace('      <a href="report.html">Report viewer</a>\n', "")  # IMP36: separate page, not in the single file
    css, n_fonts = embed_fonts((web / "css" / "app.css").read_text(), web / "fonts")
    eng_js = (web / "js" / "engine.js").read_text().replace("</script", "<\\/script")
    app_js = (web / "js" / "app.js").read_text().replace("</script", "<\\/script")
    b64 = base64.b64encode((data / "index.json.gz").read_bytes()).decode("ascii")
    b64 = "\n".join(b64[i:i + 4096] for i in range(0, len(b64), 4096))
    lit_js = (web / "js" / "literature.js").read_text().replace("</script", "<\\/script")
    fu_js = (web / "js" / "firstuse.js").read_text().replace("</script", "<\\/script")
    a11y_js = (web / "js" / "a11y.js").read_text().replace("</script", "<\\/script")  # IMP13: failure states and keyboard help
    prog_js = (web / "js" / "progress.js").read_text().replace("</script", "<\\/script")  # IMP19: progress, build id, small screens
    html = html.replace('<link rel="stylesheet" href="css/app.css">', f"<style>\n{css}</style>")
    payload = (f'<script type="application/octet-stream" id="ga-index">\n{b64}\n</script>\n'
               f'<script type="application/json" id="ga-calibration">{inline_json(cal)}</script>\n'
               f'<script type="application/json" id="ga-method">{inline_json(card)}</script>\n')
    build = os.environ.get("GENOARCH_BUILD_COMMIT", "").strip().lower()  # IMP19 F36: set by the deploy workflow (github.sha); absent for a local build
    if re.fullmatch(r"[0-9a-f]{7,40}", build):
        payload += f'<script type="application/json" id="ga-build">{inline_json({"format": "genoarch-build", "commit": build})}</script>\n'
    lit_file = data / "literature.json"
    lit_text = lit_file.read_text(encoding="utf-8") if lit_file.exists() else ""
    if lit_text.strip():  # an empty file is treated like a missing one; invalid JSON stops the build
        payload += f'<script type="application/json" id="ga-literature">{inline_json(json.loads(lit_text))}</script>\n'
    html, n1 = re.subn(r'<script src="js/engine\.js"></script>', lambda m: payload + f"<script>\n{eng_js}</script>", html)
    html, n2 = re.subn(r'<script src="js/app\.js"></script>', lambda m: f"<script>\n{app_js}</script>", html)
    html, n3 = re.subn(r'<script src="js/literature\.js"></script>', lambda m: f"<script>\n{lit_js}</script>", html)
    html, n4 = re.subn(r'<script src="js/firstuse\.js"></script>', lambda m: f"<script>\n{fu_js}</script>", html)
    html, n5 = re.subn(r'<script src="js/a11y\.js"></script>', lambda m: f"<script>\n{a11y_js}</script>", html)
    html, n6 = re.subn(r'<script src="js/progress\.js"></script>', lambda m: f"<script>\n{prog_js}</script>", html)
    if n1 != 1 or n2 != 1 or n3 != 1 or n4 != 1 or n5 != 1 or n6 != 1:
        raise SystemExit("script tags not found in index.html")
    single = out / "genoarch.html"
    single.write_text(html)
    report = {"single_file": str(single), "single_file_bytes": single.stat().st_size, "fonts_embedded": n_fonts,
              "index_gzip_bytes": (data / "index.json.gz").stat().st_size, "site": str(site), "hf_space": str(hf),
              "method_card": str(data / "method_card.json")}
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
