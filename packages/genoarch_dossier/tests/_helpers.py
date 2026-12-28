"""Small helpers shared by the tests: fresh copies of the synthetic inputs and tiny editors for them."""

import json

from genoarch_dossier import synthetic


def raw(name="full_reported"):
    """A fresh parsed copy of one synthetic input."""
    return json.loads(synthetic.input_text(name))


def step_of(data, stage):
    """The step dict of a stage inside a parsed input."""
    return next(item for item in data["steps"] if item["stage"] == stage)


def section_of(dossier, section_id):
    """A section of a built dossier by id."""
    return next(item for item in dossier.sections if item.id == section_id)
