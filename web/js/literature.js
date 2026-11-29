/* Genoarch literature library: pure helpers for the Literature page (labels, link builder, filter, sort, CSV and RIS text).
 * No DOM access and no network access, so Node can test them (tests/js/literature.test.mjs). The page code is in app.js.
 * Records come from web/data/literature.json; scripts/validate_literature.py mirrors splitAuthors, firstAuthor and linkUrl. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.GenoarchLiterature = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const TOPICS = ["RESOURCES", "PRIORITIZATION", "LANGUAGE_MODELS", "CALIBRATION", "PROGRAMS", "EVALUATION"];
  const TOPIC_LABELS = {
    RESOURCES: "Ontologies and resources", PRIORITIZATION: "Ranking methods", LANGUAGE_MODELS: "Language models",
    CALIBRATION: "Calibration and abstention", PROGRAMS: "Undiagnosed disease programs", EVALUATION: "Evaluation",
  };
  const ROLES = ["Method", "Resource", "Benchmark", "Evaluation study", "Review", "Guideline or standard", "Program report", "Commentary"];
  const ACCESS_LABELS = {
    PMC_FREE: "Free full text (PMC)", PUBLISHER_OA: "Free full text (publisher)", PREPRINT_FREE: "Free full text (preprint)",
    SUBSCRIPTION_OR_UNKNOWN: "Subscription or unknown",
  };
  const FREE_ACCESS = ["PMC_FREE", "PUBLISHER_OA", "PREPRINT_FREE"];

  const DOI_RE = /^10\.\d{4,9}\/\S+$/;
  const PMID_RE = /^\d+$/;
  const PMCID_RE = /^PMC\d+$/;
  const ARXIV_RE = /^(?:\d{4}\.\d{4,5}(?:v\d+)?|[a-z]+(?:-[a-z]+)*(?:\.[A-Z]{2})?\/\d{7}(?:v\d+)?)$/;

  const str = (v) => (v == null ? "" : String(v));

  /** Authors as listed: split on semicolons when any appears, otherwise on commas. */
  function splitAuthors(authors) {
    const a = str(authors).trim();
    return a.split(a.includes(";") ? /\s*;\s*/ : /\s*,\s*/).filter((p) => p !== "");
  }
  function firstAuthor(authors) { return splitAuthors(authors)[0] || ""; }

  function arxivId(flags) {
    for (const f of str(flags).split(";")) { const t = f.trim(); if (t.startsWith("ARXIV:")) return t.slice(6); }
    return "";
  }
  const encodePath = (s) => s.split("/").map(encodeURIComponent).join("/");

  /** The one link helper: kind is "doi", "pubmed", "pmc" or "arxiv". Returns a URL built from the record fields, or null. */
  function linkUrl(kind, rec) {
    if (kind === "doi") { const v = str(rec.doi); return DOI_RE.test(v) ? "https://doi.org/" + encodePath(v) : null; }
    if (kind === "pubmed") { const v = str(rec.pmid); return PMID_RE.test(v) ? "https://pubmed.ncbi.nlm.nih.gov/" + v + "/" : null; }
    if (kind === "pmc") { const v = str(rec.pmcid); return PMCID_RE.test(v) ? "https://pmc.ncbi.nlm.nih.gov/articles/" + v + "/" : null; }
    if (kind === "arxiv") { const v = arxivId(rec.flags); return ARXIV_RE.test(v) ? "https://arxiv.org/abs/" + encodePath(v) : null; }
    return null;
  }
  const LINK_KINDS = [["doi", "DOI"], ["pubmed", "PubMed"], ["pmc", "PMC"], ["arxiv", "arXiv"]];
  /** Links of a record in display order: [{kind, label, url}]. */
  function recordLinks(rec) {
    return LINK_KINDS.map(([kind, label]) => ({ kind, label, url: linkUrl(kind, rec) })).filter((l) => l.url);
  }
  /** The link carried by the title: DOI first, else PubMed, else arXiv, else none. */
  function titleUrl(rec) { return linkUrl("doi", rec) || linkUrl("pubmed", rec) || linkUrl("arxiv", rec); }

  const checkedDate = (rec) => str(rec.verified_utc).slice(0, 10);
  const isFree = (rec) => FREE_ACCESS.includes(rec.access);
  const topicLabel = (t) => TOPIC_LABELS[t] || str(t);

  /** Records matching every word of q (title, authors, venue, note; case-insensitive), the topic, the role and the free-access switch. */
  function filterRecords(entries, f) {
    const words = str(f && f.q).toLowerCase().split(/\s+/).filter(Boolean);
    return entries.filter((e) => {
      if (f && f.topic && e.topic !== f.topic) return false;
      if (f && f.role && e.role !== f.role) return false;
      if (f && f.free && !isFree(e)) return false;
      if (!words.length) return true;
      const hay = [e.title, e.authors, e.venue, e.note].map(str).join(" \n ").toLowerCase();
      return words.every((w) => hay.includes(w));
    });
  }

  const SORT_KEYS = {
    year: (e) => Number(e.year),
    author: (e) => firstAuthor(e.authors).toLowerCase(),
    topic: (e) => topicLabel(e.topic).toLowerCase() + "\u0000" + str(e.role).toLowerCase(),
  };
  /** Stable sort by key "year", "author" (first author) or "topic" (label, then role); dir "asc" or "desc". Ties keep the input order. */
  function sortRecords(entries, key, dir) {
    const val = SORT_KEYS[key] || SORT_KEYS.year, sign = dir === "asc" ? 1 : -1;
    return entries.map((e, i) => ({ e, i, v: val(e) })).sort((a, b) => {
      const c = a.v < b.v ? -1 : a.v > b.v ? 1 : 0;
      return c ? sign * c : a.i - b.i;
    }).map((x) => x.e);
  }

  /** Volume, issue and pages as "12(3):100-110". */
  function volumeText(e) {
    const v = str(e.volume), i = str(e.issue), p = str(e.pages);
    return (v ? v + (i ? "(" + i + ")" : "") : "") + (p ? (v ? ":" : "") + p : "");
  }

  // ---------------------------------------------------------------- clipboard text
  const CSV_COLUMNS = ["year", "authors", "title", "venue", "volume", "issue", "pages", "doi", "pmid", "pmcid", "topic", "role", "access", "checked", "note"];
  function csvCell(v) {
    let s = str(v);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // a spreadsheet would read this as a formula
    return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function toCSV(records) {
    const rows = records.map((e) => [e.year, e.authors, e.title, e.venue, e.volume, e.issue, e.pages, e.doi, e.pmid, e.pmcid,
      topicLabel(e.topic), e.role, ACCESS_LABELS[e.access] || e.access, checkedDate(e), e.note].map(csvCell).join(","));
    return [CSV_COLUMNS.join(","), ...rows].join("\n") + "\n";
  }

  const RIS_TYPE = { "Conference Paper": "CONF", Book: "BOOK", Preprint: "UNPB" };
  function toRIS(records) {
    const one = (e) => {
      const lines = [["TY", RIS_TYPE[e.pub_type] || "JOUR"]];
      splitAuthors(e.authors).filter((a) => !/^et al\.?$/i.test(a)).forEach((a) => lines.push(["AU", a]));
      lines.push(["TI", e.title], ["T2", e.venue], ["PY", e.year]);
      if (str(e.volume)) lines.push(["VL", e.volume]);
      if (str(e.issue)) lines.push(["IS", e.issue]);
      if (str(e.pages)) {
        const m = /^([^-–]+)[-–]+([^-–]+)$/.exec(str(e.pages));
        if (m) lines.push(["SP", m[1].trim()], ["EP", m[2].trim()]); else lines.push(["SP", e.pages]);
      }
      if (str(e.doi)) lines.push(["DO", e.doi]);
      if (str(e.pmid)) lines.push(["AN", "PMID " + e.pmid]);
      const url = titleUrl(e);
      if (url) lines.push(["UR", url]);
      if (str(e.note)) lines.push(["N1", e.note]);
      lines.push(["ER", ""]);
      return lines.map(([t, v]) => t + "  - " + str(v).replace(/[\r\n]+/g, " ")).join("\n");
    };
    return records.map(one).join("\n\n") + (records.length ? "\n" : "");
  }

  return { TOPICS, TOPIC_LABELS, ROLES, ACCESS_LABELS, FREE_ACCESS, splitAuthors, firstAuthor, arxivId, linkUrl, recordLinks, titleUrl,
    checkedDate, isFree, topicLabel, filterRecords, sortRecords, volumeText, toCSV, toRIS };
});
