"""genoarch_privacy: privacy and de-identification checks that run before any payload leaves the browser (SF3; research use only).

Reference implementation in Python. `assess(request)` is the single entry point; the browser Worker that ENG01 plans is not built here, and
docs/js_port_notes.md says what a port must reproduce. Nothing in this package says a payload is de-identified: reports label it `identifiable`
or `reduced`. It is not an expert determination and not HIPAA or GDPR compliance; see the README.
"""
from ._version import __version__
from .assess import AssessContext, assess, default_context, make_context, with_options
from .constants import DATE_POLICY, HASH_SCOPE, MAX_LADDER_LEVEL, TAU_CHOICES, TAU_DEFAULT
from .corpus import (
    CorpusIndex,
    CorpusRecord,
    IndexOntology,
    SliceOntology,
    build_corpus_from_store,
    dump_corpus,
    load_corpus,
    load_fixture_corpus,
    make_corpus,
)
from .fields import apply_fields, plan_fields
from .keys import derive_account_key, log_view, new_case_id, scoped_hmac
from .labels import EMPTY_TABLE, LabelTable, build_label_table, default_label_table, load_index_label_table, synthetic_label_table
from .models import PrivacyReport, PrivacyRequest
from .synthetic import generate_notes, recall_report

__all__ = [
    "AssessContext", "CorpusIndex", "CorpusRecord", "DATE_POLICY", "EMPTY_TABLE", "HASH_SCOPE", "IndexOntology", "LabelTable", "MAX_LADDER_LEVEL",
    "PrivacyReport", "PrivacyRequest", "SliceOntology", "TAU_CHOICES", "TAU_DEFAULT", "__version__", "apply_fields", "assess", "build_corpus_from_store",
    "build_label_table", "default_context", "default_label_table", "derive_account_key", "dump_corpus", "generate_notes", "load_corpus",
    "load_fixture_corpus", "load_index_label_table", "log_view", "make_context", "make_corpus", "new_case_id", "plan_fields", "recall_report",
    "scoped_hmac", "synthetic_label_table", "with_options",
]
