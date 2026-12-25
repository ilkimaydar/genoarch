"""R15 pin for the MedGemma 2 adapter: the longest generated text a response may hold (PIN15-models-003).

The request is built from the stored SYNTHETIC example (SYNTHETIC, not a real person) and the response body is invented in the test. No network, no
model, no key and no machine path is needed.
"""
import pytest
from genoarch_models import ResponseParseError, get_adapter

from ._helpers import FIXTURE_REVISION, TODAY, example


def test_a_generated_text_of_exactly_eight_thousand_characters_is_read_and_one_more_is_refused():
    """MAX_OUTPUT_TEXT (medgemma.py) is the longest text that parse_response accepts for the text tasks. No source states the number: the model card
    is gated and the input bound MAX_TEXT carries the comment "this package's own bound". The test pins the current value (a change is an owner
    decision, not a bug); the old suite refuses a text one over the bound but never shows that a text exactly at the bound is read."""
    adapter = get_adapter("medgemma")
    request = adapter.prepare_request(
        adapter.validate_input(example("medgemma_report")), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True
    )
    text = ("invented words " * 600)[:8000]
    assert len(text) == 8000
    response = adapter.parse_response({"text": text}, request)
    assert response.result["text"] == text and response.result["word_count"] == len(text.split())
    with pytest.raises(ResponseParseError):
        adapter.parse_response({"text": text + "x"}, request)
