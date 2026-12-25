"""S05 section 7, row "No VCF": the phenotype_only message asks for a VCF (a flag alone is not a message)."""
from _util import certificate, resources, s05_input
from genoarch_reconcile import reconcile


def test_phenotype_only_message_asks_for_a_vcf_when_the_gate_withholds():
    res = reconcile(s05_input("s05_abstained.input.json", variants=None), resources(), certificate())
    assert res.output.mode == "phenotype_only" and not res.output.gate.answered
    assert "VCF" in res.message and res.message.startswith("No single diagnosis can be named at your error budget.")


def test_phenotype_only_message_asks_for_a_vcf_even_when_the_gate_answers():
    res = reconcile(s05_input("s05_answered.input.json", variants=None), resources(), certificate())
    assert res.output.mode == "phenotype_only" and res.message is not None and "VCF" in res.message


def test_with_a_vcf_the_message_does_not_ask_for_one():
    withheld = reconcile(s05_input("s05_abstained.input.json"), resources(), certificate())
    answered = reconcile(s05_input("s05_answered.input.json"), resources(), certificate())
    assert "VCF" not in withheld.message and answered.message is None
