"""Merging and de-duplication of calls from several callers at the spec's tolerance (reciprocal overlap 0.8), and `origin` from trio genotypes."""

from genoarch_svcnv.merge import event_id, merge_calls, origin_of
from genoarch_svcnv.parse_cnv import parse_cnv_table
from genoarch_svcnv.parse_vcf import parse_sv_vcf

from ._helpers import ROLES, row, vcf


def calls(caller, *rows):
    return parse_sv_vcf(vcf(*rows), caller=caller, roles=ROLES).calls


def test_event_id_format():
    assert event_id("3", 1000000, 1180000, "DEL") == "sv-3-1000000-1180000-DEL"


def test_two_callers_merge_and_the_first_in_input_is_nominal():
    a = calls("one", row(pos=1000000, info="SVTYPE=DEL;END=1100000;CIPOS=-50,50"))
    b = calls("two", row(pos=999500, info="SVTYPE=DEL;END=1100400;CIEND=-20,20"))
    events, removed = merge_calls(a + b, roles_present=True)
    assert removed == 0 and len(events) == 1
    event = events[0]
    assert event.id == "sv-3-1000000-1100000-DEL" and event.callers == ("one", "two") and len(event.members) == 2
    # caller two starts 500 earlier: the start interval widens to hold it; the end interval holds 1100400 +-20
    assert event.ci_start == (-500, 50) and event.ci_end == (0, 420)


def test_exact_threshold_merges_and_one_base_less_does_not():
    base = calls("one", row(pos=1, info="SVTYPE=DEL;END=101"))  # 101 bases
    just_in = calls("two", row(pos=21, info="SVTYPE=DEL;END=121"))  # shares 81 of 101 bases
    just_out = calls("three", row(pos=22, info="SVTYPE=DEL;END=122"))  # shares 80 of 101 bases
    assert len(merge_calls(base + just_in)[0]) == 1
    assert len(merge_calls(base + just_out)[0]) == 2
    assert len(merge_calls(base + just_out, overlap_min=0.7)[0]) == 1


def test_type_and_contig_keep_events_apart():
    pieces = calls("one", row(), row(chrom="4", vid="b"), row(alt="<DUP>", info="SVTYPE=DUP;END=1180000;SVLEN=180000", vid="c"))
    events, _ = merge_calls(pieces)
    assert [e.id for e in events] == ["sv-3-1000000-1180000-DEL", "sv-4-1000000-1180000-DEL", "sv-3-1000000-1180000-DUP"]


def test_exact_duplicates_from_one_caller_are_removed_and_counted():
    one = calls("one", row())
    twin = [one[0].__class__(**{**one[0].__dict__, "call_id": "one:99"})]
    events, removed = merge_calls(one + twin)
    assert len(events) == 1 and removed == 1


def test_events_keep_input_order_not_coordinate_order():
    pieces = calls("one", row(chrom="5", pos=2000000, info="SVTYPE=DEL;END=2090000", vid="b"), row(vid="a"))
    assert [e.id for e in merge_calls(pieces)[0]] == ["sv-5-2000000-2090000-DEL", "sv-3-1000000-1180000-DEL"]


def test_merge_is_independent_of_how_the_calls_are_listed_inside_a_group_boundary():
    a = calls("one", row(pos=1000000, info="SVTYPE=DEL;END=1100000"))
    b = parse_cnv_table("3\t999999\t1100100\tDEL\n", caller="two").calls
    first = merge_calls(a + b)[0]
    second = merge_calls(b + a)[0]
    assert len(first) == len(second) == 1 and first[0].callers == second[0].callers == ("one", "two")
    assert first[0].id != second[0].id  # the nominal call is the first one listed, by design


def test_point_events_merge_by_position_and_mate():
    ins = calls(
        "one",
        row(ref="A", alt="A" + "C" * 80, info="CIPOS=-10,10;IMPRECISE", pos=5000),
        row(ref="A", alt="A" + "G" * 90, info="CIPOS=-10,10;IMPRECISE", pos=5005, vid="b"),
    )
    assert len(merge_calls(ins)[0]) == 1  # insertions 5 bp apart inside a +-10 bp interval are one event
    other = calls("two", row(ref="A", alt="A" + "T" * 70, info="CIPOS=-10,10;IMPRECISE", pos=5003))
    assert len(merge_calls(ins[:1] + other)[0]) == 1
    far = calls("three", row(ref="A", alt="A" + "T" * 70, info="CIPOS=-10,10;IMPRECISE", pos=9000))
    assert len(merge_calls(ins[:1] + far)[0]) == 2


def test_cnv_table_and_vcf_calls_merge_and_copy_number_is_kept():
    table = parse_cnv_table("3\t999999\t1180000\tDEL\t1\n", caller="two").calls
    events, _ = merge_calls(calls("one", row()) + table)
    assert len(events) == 1 and events[0].copy_number == 1 and events[0].callers == ("one", "two")


def test_origin_rules():
    def origin(gts):
        return merge_calls(calls("one", row(gts=gts)), roles_present=True)[0][0].origin

    assert origin("0/1\t0/0\t0/0") == "de_novo_candidate"
    assert origin("0/1\t0/1\t0/0") == "inherited" and origin("0/1\t0/0\t1/1") == "inherited"
    assert origin("0/1\t./.\t0/0") == "unknown" and origin("0/0\t0/0\t0/0") == "unknown"
    assert merge_calls(calls("one", row()), roles_present=False)[0][0].origin == "unknown"


def test_origin_of_reads_every_member():
    a = calls("one", row(gts="0/1\t0/0\t0/0"))
    b = calls("two", row(gts="0/1\t0/1\t0/0"))
    assert origin_of(a, True) == "de_novo_candidate" and origin_of(a + b, True) == "inherited"
