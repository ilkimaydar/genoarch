"""SB3-11: limiter, back-off, cache, egress classes and ledger rows over a replay transport. SYNTHETIC fixtures only; nothing opens a connection."""

from datetime import datetime, timezone

import genoarch_mito_validity_ext as ext
import pytest
from genoarch_connectors import EuropePmcSearch, NcbiESearch
from genoarch_connectors.errors import EgressRefusedError, InvalidArgumentError
from genoarch_mito_validity import EgressConsent, FunctionSource, RateLimited, SourceQuery

NOW = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
E1 = SourceQuery(gene="SYN_G", variant=None, text="gene=SYN_G;variant=", egress="E1")
E2 = SourceQuery(gene="SYN_G", variant="MT-3243-A-G", text="gene=SYN_G;variant=m.3243A>G", egress="E2")
CONSENT = EgressConsent(ledger_id="led_syn_0001")


class Clock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def read(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds


def _page(items, **extra):
    return {"hitCount": len(items), "resultList": {"result": items}, **extra}


def _item(pmid="9000001", doi="10.9999/syn.001", first="2020-01-01", pub=None, **kw):
    base = {
        "id": pmid,
        "source": "MED",
        "pmid": pmid,
        "doi": doi,
        "title": "SYNTHETIC title",
        "firstIndexDate": first,
        "firstPublicationDate": pub or first,
        "isOpenAccess": "Y",
        "pubType": "case reports",
    }
    base.update(kw)
    return base


def _epmc(query, items, status=200, cursor="*", egress_gate=False, page_size=100, **extra):
    request = EuropePmcSearch().build_request(query=query, page_size=page_size, result_type="lite", cursor_mark=cursor, egress_gate_passed=egress_gate)
    return ("europepmc.search", request, status, _page(items, **extra))


def _crossref(doi, status=200, body=None):
    return ("crossref.works", ext.CrossrefWorks().build_request(doi=doi), status, body if body is not None else {"message": {"DOI": doi}})


# ------------------------------------------------------------------ limiter and back-off
def test_limiter_waits_only_for_the_remainder():
    clock = Clock()
    limiter = ext.RequestLimiter(1.0, clock.read, clock.sleep)
    assert limiter.wait() == 0.0
    clock.t += 0.25
    assert limiter.wait() == pytest.approx(0.75)
    clock.t += 5
    assert limiter.wait() == 0.0 and clock.slept == [pytest.approx(0.75)]
    with pytest.raises(ValueError):
        ext.RequestLimiter(-1, clock.read, clock.sleep)


def test_default_intervals_follow_the_sources():
    assert ext.DEFAULT_INTERVALS == {"www.ebi.ac.uk": 1.0, "eutils.ncbi.nlm.nih.gov": 0.34, "api.crossref.org": 1.0}


def test_paced_transport_paces_per_host_and_keeps_the_requests():
    clock = Clock()
    replay = ext.synthetic_replay([_crossref("10.9999/syn.001"), _crossref("10.9999/syn.002"), _epmc('"SYN_G"', [])])
    paced = ext.PacedTransport(replay, clock.read, clock.sleep)
    for entry in (_crossref("10.9999/syn.001"), _crossref("10.9999/syn.002"), _epmc('"SYN_G"', [])):
        paced.send(entry[1])
    assert clock.slept == [1.0] and len(paced.sent) == 3  # only the second Crossref request waited


def test_backoff_schedule_is_2_4_8_16_16_then_gives_up():
    clock = Clock()
    calls = []

    def always():
        calls.append(1)
        raise RateLimited()

    with pytest.raises(RateLimited):
        ext.with_backoff(always, clock.sleep)
    assert clock.slept == list(ext.BACKOFF_SECONDS) == [2.0, 4.0, 8.0, 16.0, 16.0] and len(calls) == 6


def test_backoff_returns_after_a_retry():
    clock, state = Clock(), {"n": 0}

    def flaky():
        state["n"] += 1
        if state["n"] < 3:
            raise RateLimited()
        return "ok"

    assert ext.with_backoff(flaky, clock.sleep) == "ok" and clock.slept == [2.0, 4.0]


# ------------------------------------------------------------------ Crossref
def test_crossref_request_has_no_parameters_or_contact_data():
    request = ext.CrossrefWorks().build_request(doi="10.9999/syn.001")
    assert request.host == "api.crossref.org" and not request.params
    assert "mailto" not in request.url and "@" not in request.url
    for bad in ("not a doi", "10.9999/x y", "10.9999/x?mailto=a", "", "10.99/x"):
        with pytest.raises(InvalidArgumentError):
            ext.CrossrefWorks().build_request(doi=bad)


def _client(entries, clock=None):
    clock = clock or Clock()
    paced = ext.PacedTransport(ext.synthetic_replay(entries), clock.read, clock.sleep)
    return ext.CrossrefStatusClient(paced, lambda: NOW, clock.sleep), clock, paced


def _notice(kind="retraction", date=(2022, 3, 1)):
    entry = {"type": kind, "label": kind.title(), "source": "publisher"}
    if date:
        entry["updated"] = {"date-parts": [list(date)]}
    return {"message": {"DOI": "10.9999/syn.001", "updated-by": [entry]}}


def test_crossref_retraction_correction_and_clear():
    client, _, _ = _client(
        [_crossref("10.9999/syn.001", body=_notice()), _crossref("10.9999/syn.002", body=_notice("correction", (2021, 6, 1))), _crossref("10.9999/syn.003")]
    )
    assert [(n.type, n.date) for n in client.lookup("10.9999/syn.001")] == [("retraction", "2022-03-01")]
    assert [(n.type, n.date) for n in client.lookup("10.9999/syn.002")] == [("correction", "2021-06-01")]
    assert client.lookup("10.9999/syn.003") == ()


def test_crossref_undated_notice_or_odd_type_is_unchecked_not_clear():
    client, _, _ = _client([_crossref("10.9999/syn.001", body=_notice(date=None)), _crossref("10.9999/syn.002", body=_notice(kind="Bad Type!"))])
    assert client.lookup("10.9999/syn.001") is None and client.lookup("10.9999/syn.002") is None


def test_crossref_unknown_doi_and_server_error_are_unchecked():
    client, _, _ = _client([_crossref("10.9999/syn.404", status=404, body={}), _crossref("10.9999/syn.500", status=500, body={})])
    assert client.lookup("10.9999/syn.404") is None and client.lookup("10.9999/syn.500") is None


def test_crossref_rate_limit_backs_off_and_then_gives_up_unchecked():
    client, clock, _ = _client([_crossref("10.9999/syn.429", status=429, body={})])
    assert client.lookup("10.9999/syn.429") is None
    assert [s for s in clock.slept if s >= 2.0] == [2.0, 4.0, 8.0, 16.0, 16.0] and client.requests == 6


def test_crossref_cache_serves_repeats_and_does_not_cache_failures():
    client, _, paced = _client([_crossref("10.9999/syn.001", body=_notice()), _crossref("10.9999/syn.404", status=404, body={})])
    client.lookup("10.9999/syn.001"), client.lookup("10.9999/SYN.001"), client.lookup("10.9999/syn.404"), client.lookup("10.9999/syn.404")
    assert client.requests == 3 and len(paced.sent) == 3


def test_crossref_garbage_body_is_unchecked():
    client, _, _ = _client([_crossref("10.9999/syn.001", body=["not", "a", "mapping"])])
    assert client.lookup("10.9999/syn.001") is None


# ------------------------------------------------------------------ Europe PMC and PubMed
def _source(entries, **kw):
    clock = Clock()
    log = ext.RequestLog()
    paced = ext.PacedTransport(ext.synthetic_replay(entries), clock.read, clock.sleep)
    return ext.EuropePmcSource(paced, lambda: NOW, log=log, **kw), log, paced


def test_query_text_is_the_quoted_gene_and_for_e2_at_most_six_variant_forms():
    assert ext.europe_pmc_query(E1) == '"SYN_G"'
    text = ext.europe_pmc_query(E2)
    assert text.startswith('"SYN_G" AND (') and '"m.3243A>G"' in text and text.count(" OR ") <= 5 and "@" not in text


def test_source_reads_a_page_and_drops_records_without_dates():
    undated = _item(pmid="9000002", first="")
    source, log, _ = _source([_epmc('"SYN_G"', [_item(), undated, _item(pmid="9000003", doi="not a doi")])])
    result = source.search(E1)
    assert result.ok and [r.id for r in result.records] == ["PMID:9000001", "PMID:9000003"] and result.total == 3
    assert result.records[0].match_basis == "gene_only" and result.records[0].lookup_ok is False and result.records[1].doi is None
    assert log.dropped_no_date == 1 and [r.egress for r in log.rows] == ["E1"]


def test_source_follows_the_cursor_to_the_page_limit():
    entries = [_epmc('"SYN_G"', [_item()], nextCursorMark="AAA", page_size=1), _epmc('"SYN_G"', [_item(pmid="9000002", doi=None)], cursor="AAA", page_size=1)]
    source, _, paced = _source(entries, page_size=1)
    assert [r.id for r in source.search(E1).records] == ["PMID:9000001", "PMID:9000002"] and len(paced.sent) == 2


def test_e2_needs_the_setting_and_a_consent_and_writes_a_ledger_row():
    source, _, _ = _source([])
    with pytest.raises(EgressRefusedError):
        source.search(E2)
    query = ext.europe_pmc_query(E2)
    source, log, _ = _source([_epmc(query, [_item()], egress_gate=True)], consent=CONSENT)
    assert source.search(E2).ok and log.rows[0].egress == "E2" and log.rows[0].ledger_id == "led_syn_0001" and len(log.rows[0].text_sha256) == 64
    refused, _, _ = _source([], consent=CONSENT, settings=ext.Settings(variant_egress="E1_only"))
    with pytest.raises(EgressRefusedError):
        refused.search(E2)


def test_a_rate_limit_raises_for_the_retrying_wrapper_and_a_server_error_gives_ok_false():
    source, _, _ = _source([_epmc('"SYN_G"', [], status=429)])
    with pytest.raises(RateLimited):
        source.search(E1)
    source, log, _ = _source([_epmc('"SYN_G"', [], status=500)])
    assert source.search(E1).ok is False
    source, log, _ = _source(
        [("europepmc.search", EuropePmcSearch().build_request(query='"SYN_G"', page_size=100, result_type="lite"), 200, {"unexpected": True})]
    )
    assert source.search(E1).ok is False and log.unreadable_pages == 1


def test_make_literature_source_serves_the_last_good_answer_while_the_service_is_down():
    from genoarch_connectors.wire import Response

    clock = Clock()
    replay = ext.synthetic_replay([_epmc('"SYN_G"', [_item()])])

    class Flaky:
        def __init__(self):
            self.n = 0

        def send(self, request):
            self.n += 1
            return replay.send(request) if self.n == 1 else Response(500, (), b"{}", "replay:SYNTHETIC")

    source = ext.make_literature_source(Flaky(), lambda: NOW, clock.sleep)
    first, second = source.search(E1), source.search(E1)
    assert first.ok and not first.cached and second.ok and second.cached and second.records == first.records


def test_pubmed_ids_are_a_recall_check_only():
    request = NcbiESearch().build_request(db="pubmed", term='"SYN_G"', retmax=200)
    body = {"esearchresult": {"count": "2", "idlist": ["9000001", "9000009"]}}
    clock = Clock()
    transport = ext.synthetic_replay([("ncbi.esearch", request, 200, body)])
    hits = ext.PubMedPmidSource(transport, lambda: NOW).pmids(E1)
    assert hits.ok and hits.pmids == ("9000001", "9000009") and hits.total == 2
    record = FunctionSource("s", lambda q: []).search(E1)
    assert record.ok and ext.missing_from(hits, [ext.to_literature_record_for_test()] if False else []) == ("PMID:9000001", "PMID:9000009")
    assert clock.t == 0.0


def test_a8_flags_a_request_whose_query_holds_phenotype_text_or_a_contact_address():
    clean = EuropePmcSearch().build_request(query='"SYN_G"', page_size=100, result_type="lite")
    assert ext.a8_findings([clean]) == []
    from genoarch_connectors.wire import make_request

    dirty = make_request(
        "GET",
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        params={"query": "gene SYN_G patient with seizures contact someone" + chr(64) + "example.invalid"},
    )
    assert ext.a8_findings([clean, dirty]) == ["request 1: query"]


def test_no_request_built_here_carries_a_contact_address_key_or_token():
    requests = [
        ext.CrossrefWorks().build_request(doi="10.9999/syn.001"),
        NcbiESearch().build_request(db="pubmed", term='"SYN_G"'),
        EuropePmcSearch().build_request(query='"SYN_G"'),
    ]
    for request in requests:
        flat = request.url + repr(request.params) + repr(request.headers)
        assert "@" not in flat and "mailto" not in flat.lower() and "api_key" not in flat.lower() and "token" not in flat.lower()
