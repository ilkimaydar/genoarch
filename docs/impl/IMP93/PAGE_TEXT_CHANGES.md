# IMP93: visible text changes of the report page

None. `web/report.html`, `web/js/report_view.js`, `web/js/report_data.js`, `web/css/report.css` and `web/data/report_example.synthetic.json` were not edited,
so no visible sentence, status word or label of the report page changed and `docs/user/PREVIEW_PAGES.md` needs no regeneration for this wave.

Why the page rows were left alone:

* V17-IMP36-002 (a hypothesis with a null disease id refuses the whole report): whether S17 allows a hypothesis without a disease is the choice of theme TH04,
  which register row OWN05-084 holds open. The refusal sentence today reads "A hypothesis needs a gene symbol and a disease id." and stays as it is.
* V17-IMP36-003 (the specification example fails its own schema on the `_label` key): the page already ignores keys that start with an underscore, and the
  example and its schema copy are pinned by digest in `tests/core/test_report_static.py`; the repair is in the S17 schema, which is the specification owner's.
