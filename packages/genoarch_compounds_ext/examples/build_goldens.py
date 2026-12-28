"""Rebuild the golden outputs of the worked example from the two example inputs (SYNTHETIC data only; nothing is read from or sent to a service).

Run from the package folder: `python examples/build_goldens.py` (add `--check` to compare instead of write). The goldens are byte-stable: sorted keys, an indent
of one space, a final newline. Every JSON golden carries the top-level `synthetic_notice`; the text golden starts with the notice line.
"""

import json
import os
import sys
from dataclasses import replace

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = os.path.dirname(HERE)
SIBLINGS = ("genoarch_compounds", "genoarch_schema", "genoarch_resources", "genoarch_prov", "genoarch_connectors", "genoarch_gov")
for _entry in [os.path.join(os.path.dirname(PACKAGE), name) for name in SIBLINGS] + [PACKAGE]:
    if _entry not in sys.path:
        sys.path.insert(0, _entry)
NOTICE = "SYNTHETIC, not a real person"


def _dump(obj):
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def build():
    from genoarch_compounds_ext import defaults, exposure, profile

    with open(os.path.join(HERE, "profile_input.json"), encoding="utf-8") as handle:
        pdoc = json.load(handle)
    with open(os.path.join(HERE, "exposure_input.json"), encoding="utf-8") as handle:
        edoc = json.load(handle)
    pin = profile.validate_input(pdoc)
    ws = sorted(pin.activities)
    on = replace(defaults.DEFAULTS, share_alike_panel=True)
    full = replace(on, prediction_lane=True)
    einp = exposure.ExposureInput.model_validate(edoc)
    pins = dict(edoc["pins"])
    ecp = sorted(einp.compounds)
    outs = {
        "12b_default.json": {"settings": "defaults", "output": profile.build_profile(pin, ws)},
        "12b_panel_on.json": {"settings": "share_alike_panel on", "output": profile.build_profile(pin, ws, settings=on)},
        "12b_panel_on_asof_2016.json": {
            "settings": "share_alike_panel on; as-of 2016-12-31",
            "output": profile.build_profile(pin, ws, settings=on, as_of="2016-12-31"),
        },
        "14a_panel_on.json": {"settings": "share_alike_panel on; prediction_lane on", "output": exposure.build_14a(einp, ecp, pins=pins, settings=full)},
        "12a_panel_on.json": {"settings": "share_alike_panel on; prediction_lane on", "output": exposure.build_12a(einp, ecp, pins=pins, settings=full)},
        "14a_default.json": {"settings": "defaults", "output": exposure.build_14a(einp, ecp, pins=pins)},
    }
    files = {name: _dump({"synthetic_notice": NOTICE, **body}) for name, body in outs.items()}
    lay = exposure.lay_view_14a(outs["14a_panel_on.json"]["output"])
    files["14a_panel_on_lay_view.txt"] = NOTICE + "\n" + lay + "\n"
    return files


def main(argv):
    files = build()
    check = "--check" in argv
    bad = 0
    for name, text in sorted(files.items()):
        path = os.path.join(HERE, "golden", name)
        if check:
            same = os.path.exists(path) and open(path, encoding="utf-8").read() == text
            print(("PASS " if same else "FAIL ") + name)
            bad += 0 if same else 1
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            print("wrote " + name)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
