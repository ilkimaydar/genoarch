"""R15 pin for the AlphaMissense lookup adapter: the shape of the class label in a found row (PIN15-models-010).

The request is built from the stored SYNTHETIC example (SYNTHETIC, not a real person) and the response bodies are invented in the test. No network,
no model, no key and no machine path is needed.
"""
import pytest
from genoarch_models import ResponseParseError, get_adapter

from ._helpers import FIXTURE_REVISION, TODAY, example


def test_a_class_label_is_two_to_forty_eight_lower_case_characters():
    """CLASS_LABEL (alphamissense.py) is the shape of the class label that a found row may carry: 2 to 48 characters, the first a lower-case letter, the
    rest lower-case letters, digits or underscore. The module docstring says the provider's class labels were not read (UNVERIFIED), so
    the shape is this package's own and no source states the limit. The test pins the current shape (a change is an owner decision, not a bug)."""
    adapter = get_adapter("alphamissense")
    request = adapter.prepare_request(
        adapter.validate_input(example("alphamissense")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True
    )

    def body(label):
        return {"found": True, "score": 0.5, "class_label": label}

    for good in ["ab", "a" * 48, "a1", "a_" + "b" * 10, "label_two"]:
        assert adapter.parse_response(body(good), request).result["class_label"] == good
    for bad in ["", "a", "a" * 49, "Ab", "aB", "1a", "_a", "a-b", "a b", "a.b", "a\u00e9"]:
        with pytest.raises(ResponseParseError) as raised:
            adapter.parse_response(body(bad), request)
        assert "class_label" in str(raised.value)
