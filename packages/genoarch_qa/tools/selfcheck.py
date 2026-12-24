"""Seeded-mutation self-check of the quality gate's own tests.

Each mutant changes one rule in one module (a threshold off by one, a status mapped to the wrong verdict, a check dropped). The test suite is run on a
temporary copy with the mutant in place; a mutant is KILLED when at least one test fails and SURVIVED when the whole suite stays green. A surviving mutant
is a rule that no test pins down. The unmutated copy is run first and must be green.

    python tools/selfcheck.py                run every mutant (a few minutes; use nice and a log file)
    python tools/selfcheck.py --list         list the mutants and what each changes
    python tools/selfcheck.py --only R01,E05 run the named mutants only

The run never reads GENOARCH_SPEC_DIR (the mutants must be caught without the spec-owned examples), never touches the network and never edits the
sources under test: it works in a copy under the system temporary directory. Exit code 0 when at least 90 percent of the mutants were killed.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "genoarch_qa"
SIBLING = ROOT.parent / "genoarch_schema"
THRESHOLD = 0.90
IGNORED_TESTS = ("tests/test_selfcheck_table.py",)  # it compares the sources with this table, so any mutant would trip it


@dataclass(frozen=True)
class Mutant:
    """One seeded fault: `old` occurs exactly once in `module` and is replaced by `new`."""

    mutant_id: str
    module: str
    old: str
    new: str
    what: str


def _m(mutant_id: str, module: str, old: str, new: str, what: str) -> Mutant:
    return Mutant(mutant_id, module, old, new, what)


MUTANTS: tuple[Mutant, ...] = (
    # ---- the SL10 verdict rules ------------------------------------------------------------------------------------------------------------
    _m("R01", "rules.py", "level = LEVEL_HOLD if changed_unattributed > 0 else LEVEL_NONE", "level = LEVEL_HOLD if changed_unattributed > 1 else LEVEL_NONE",
       "one unattributed golden change no longer holds the release"),
    _m("R02", "rules.py", 'if status == "FAIL":\n        return LEVEL_HOLD', 'if status == "FAIL":\n        return LEVEL_ABSTAIN',
       "a FAIL abstains instead of holding"),
    _m("R03", "rules.py", 'return LEVEL_ABSTAIN if reason_code == "PIN_DRIFT" else LEVEL_NONE', "return LEVEL_NONE",
       "a stale report_only measurement no longer abstains"),
    _m("R04", "rules.py", 'if status == "NOT_RUN" or reason_code == "PIN_DRIFT":', 'if status == "NOT_RUN":',
       "PIN_DRIFT on a row that is not NOT_RUN no longer abstains"),
    _m("R05", "rules.py", 'return LEVEL_NONE if row_class == "blocked_allowed" else LEVEL_ABSTAIN', "return LEVEL_NONE", "BLOCKED is allowed on every class"),
    _m("R06", "rules.py", "level = max(level, row_level(row_class, status, reason_code))", "level = row_level(row_class, status, reason_code)",
       "the last row decides instead of the worst row"),
    _m("R07", "rules.py", 'GATING_CLASSES = frozenset({"blocker", "fail_closed", "blocked_allowed"})',
       'GATING_CLASSES = frozenset({"blocker", "blocked_allowed"})',
       "fail_closed is no longer a gating class"),
    _m("R08", "rules.py", "if row_level(row[1], row[2], row[3]) == LEVEL_ABSTAIN:", "if row_level(row[1], row[2], row[3]) >= LEVEL_ABSTAIN:",
       "the abstention message may name a failing row"),
    _m("R09", "rules.py", '"No release was declared and the previous release stays current. This is not a test failure."',
       '"No release was declared. This is not a test failure."', "the SL10 abstention message loses a sentence"),
    _m("R10", "rules.py", '"LEAKAGE_UNSTRATIFIED": "declare the items in section 8.2 (1) to (4) and add the overlap and no-overlap strata",',
       '"LEAKAGE_UNSTRATIFIED": "run the test for {criterion_id}",', "the leakage abstention names the wrong resolving action"),
    _m("R11", "rules.py", '"PIN_DRIFT": "re-measure {criterion_id} on the candidate pins",', '"PIN_DRIFT": "run the test for {criterion_id}",',
       "pin drift names the wrong resolving action"),
    _m("R12", "rules.py", '"blocker": frozenset({"PASS", "FAIL", "NOT_RUN", "BLOCKED"}),', '"blocker": frozenset({"PASS", "FAIL", "NOT_RUN"}),',
       "a blocker row can no longer be BLOCKED"),
    _m("R13", "rules.py", '"report_only": frozenset({"REPORTED", "NOT_RUN"}),', '"report_only": frozenset({"REPORTED", "NOT_RUN", "FAIL"}),',
       "a report_only row may FAIL"),
    _m("R14", "rules.py", "return VERDICTS.index(verdict)", "return VERDICTS.index(verdict) % 2", "the verdict order loses its top rank"),
    # ---- the engine --------------------------------------------------------------------------------------------------------------------------
    _m("E01", "engine.py", "    if differing:", '    if differing and measurement.status != "FAIL":', "a FAIL measured on other pins is kept"),
    _m("E02", "engine.py", "criterion.class_ in rules.GATING_CLASSES:", 'criterion.class_ == "blocker":',
       "an UNSET threshold is checked on blocker rows only"),
    _m("E03", "engine.py", 'judged = measurement.status in ("PASS", "FAIL", "FALLBACK")', 'judged = measurement.status in ("PASS", "FAIL")',
       "a FALLBACK against an UNSET threshold is judged"),
    _m("E04", "engine.py", 'measurement.reason_code or "NOT_RUN", measurement.note)', '"NOT_RUN", measurement.note)',
       "a NOT_RUN measurement loses its own reason code"),
    _m("E05", "engine.py", "if measurement is not None:", "if False:", "a measurement for a criterion with no acceptance test is accepted"),
    _m("E06", "engine.py", "for k in set(left) | set(right) if", "for k in set(left) if", "a pin the measurement lacks is not drift"),
    _m("E07", "engine.py", "if left.get(k) != right.get(k))", "if left.get(k, right.get(k)) != right.get(k))", "a missing measured pin is not drift"),
    _m("E08", "engine.py", "        if m.criterion_id in by_id:", "        if False:", "two measurements for one criterion are accepted"),
    _m("E09", "engine.py", "    if unknown:", "    if False:", "a measurement for an unknown criterion is accepted"),
    _m("E10", "engine.py", "rules.decide((t[1:] for t in tuples), golden_diff.changed_unattributed)",
       "rules.decide((t[1:] for t in tuples), golden_diff.changed_attributed)", "the verdict counts attributed instead of unattributed golden changes"),
    _m("E11", "engine.py", 'reason = first[3] or "NOT_RUN"', 'reason = "NOT_RUN"', "the abstention message always names NOT_RUN"),
    _m("E12", "engine.py", "if changed_thresholds and code_under_test_changed:", "if changed_thresholds or code_under_test_changed:",
       "the gate refuses on a threshold edit alone or a code change alone"),
    _m("E13", "engine.py", "if len(set(tags)) > 1:", "if len(tags) > 1:", "one tag listed twice counts as two tags"),
    _m("E14", "engine.py", "known_ids=(c.criterion_id for c in registry.criteria))", "known_ids=None)",
       "a R1 evaluation rejects a measurement for a R2 criterion"),
    _m("E15", "engine.py", "if level == rules.LEVEL_HOLD:", "if level >= rules.LEVEL_ABSTAIN:", "an abstaining row is listed as a hold"),
    _m("Y01", "registry.py", 'if target == "R2" or c.target == "R1"]', 'if target == "R2" or c.target == "R2"]', "R1 needs the R2-only criteria"),
    # ---- golden comparison ---------------------------------------------------------------------------------------------------------------
    _m("G01", "golden.py", "ok = abs(actual - expected) <= abs_tol", "ok = abs(actual - expected) < abs_tol", "the tolerance boundary is exclusive"),
    _m("G02", "golden.py", "return isinstance(value, (int, float)) and not isinstance(value, bool)", "return isinstance(value, (int, float))",
       "a boolean is a number"),
    _m("G03", "golden.py", "ok = None not in items and len(set(items)) == len(items) and set(items) == set(wanted)",
       "ok = None not in items and set(items) == set(wanted)", "a repeated item passes the rank_set rule"),
    _m("G04", "golden.py", "ok = left is not None and left == right", "ok = left is not None", "the exact rule accepts any hashable value"),
    _m("G05", "golden.py", "    if hash_match:\n        return CaseResult(case.case_id, True, True, (), actual_hash)",
       "    if hash_match is not False:\n        return CaseResult(case.case_id, True, True, (), actual_hash)",
       "a case with no stored hash is identical without its field rules"),
    _m("G06", "golden.py", 'elif (attributions or {}).get(result.case_id, "unattributable") != "unattributable":',
       'elif (attributions or {}).get(result.case_id, "unattributable") == "unattributable":', "attributed and unattributed changes swap"),
    _m("G07", "golden.py", "if diff.changed_attributed and not changes_approved:", "if diff.changed_attributed:",
       "an approved snapshot change stays unapproved"),
    _m("G08", "golden.py", "if len(named) < max(1, min_approvers):", "if len(named) <= max(1, min_approvers):", "one approver too many is required"),
    _m("G09", "golden.py", "if not update_commit or not code_commit or update_commit == code_commit:", "if not update_commit or update_commit == code_commit:",
       "an update with no code commit named is accepted"),
    _m("G10", "golden.py", 'return hash_ref[7:] if hash_ref.startswith("sha256:") else hash_ref',
       'return hash_ref[8:] if hash_ref.startswith("sha256:") else hash_ref',
       "the sha256 prefix is cut one character too far"),
    _m("G11", "golden.py", "if not _is_number(expected) or abs_tol is None:", "if not _is_number(expected):", "an abs_tol rule without a tolerance raises"),
    _m("G12", "golden.py", "    if not suite_ran:", "    if False:", "a golden suite that did not run is reported as run"),
    # ---- leakage ---------------------------------------------------------------------------------------------------------------------------
    _m("L01", "leakage.py", 'if case.use != "accuracy":', 'if case.use == "accuracy":', "regression cases are checked for a record instead of accuracy cases"),
    _m("L02", "leakage.py", 'if r.guard_result.status == "LEAKAGE_UNSTRATIFIED"]', 'if r.guard_result.status != "PASS"]',
       "a record that passes with a label counts as unstratified"),
    _m("L03", "leakage.py", "    if not records:", "    if False:", "no leakage record at all passes the gate"),
    _m("L04", "leakage.py", "elif record.guard_result.accuracy_claim_allowed is not True:", "elif record.guard_result.accuracy_claim_allowed is None:",
       "a record that forbids accuracy claims allows them"),
    # ---- wording ---------------------------------------------------------------------------------------------------------------------------
    _m("W01", "wording.py", "near = any(s < end + window and e > start - window for s, e in strict_spans)",
       "near = any(s < end + window for s, e in strict_spans)",
       "a strict figure any distance before the headline counts as beside it"),
    _m("W02", "wording.py", "if context.search(around) and not any(s <= start < e for s, e in hits):", "if not any(s <= start < e for s, e in hits):",
       "a rounded figure counts as a headline without its metric's context words"),
    _m("W03", "wording.py", "if found != hpo_date:", "if found == hpo_date:", "an altered HPO date passes and the pinned date is flagged"),
    _m("W04", "wording.py", "if not any(hpo_version in line and hpo_date in line for _, line in hpo_lines):",
       "if not any(hpo_version in line or hpo_date in line for _, line in hpo_lines):", "the HPO version or the date alone is enough"),
    _m("W05", "wording.py", "if not any(s <= m.start() and m.end() <= e for s, e in spans):", "if not any(s <= m.start() for s, e in spans):",
       "research-use-only wording after the approved notice is covered by it"),
    _m("W06", "wording.py", 'if any(f.code in ("RUO_NOTICE_UNSET", "HPO_PIN_UNSET") for f in findings):',
       'if any(f.code in ("RUO_NOTICE_UNSET",) for f in findings):',
       "an unset HPO pin is a failure instead of missing input"),
    _m("W07", "wording.py", "if files_checked <= 0:", "if files_checked < 0:", "no file checked passes the headline rule"),
    _m("W08", "wording.py", "elif not LABEL.search(text[max(0, start - window): end + window]):", "elif False:", "a headline pair without a label passes"),
    # ---- release notes, attribution, abstention map -----------------------------------------------------------------------------------------
    _m("N01", "notes.py", 'elif cause == "data pin":', 'elif cause == "model":', "the as-of label rule applies to the wrong cause"),
    _m("N02", "notes.py", "same_under_rule = values_match(rule.rule, old_value, rule.abs_tol, new_value)[0]", "same_under_rule = False",
       "the old number may never be quoted as the same under its rule"),
    _m("N03", "notes.py", "return sorted(moved, key=lambda m: (m.description, m.number_id))", "return sorted(moved, key=lambda m: m.number_id)",
       "moved numbers are not sorted by description"),
    _m("A01", "attribution.py", "if flipped and not resources:", "if flipped:", "a code flip with pin sets is attributed to code"),
    _m("A02", "attribution.py", 'if delta.get("integrity") != "reproduced":', "if False:", "a delta that did not reproduce R0 is used"),
    _m("A03", "attribution.py", "if unknown or len(kinds) != 1:", "if unknown or len(kinds) > 2:", "two kinds of pin are attributed to one"),
    _m("B01", "abstain.py", "if mapped is not None and mapped != reason:", "if False:", "a stated reason that disagrees with the map is accepted"),
    _m("B02", "abstain.py", "if reason not in ALL_REASONS:", "if reason not in A10_REASONS:", "the proposed F15 reasons are refused"),
    # ---- model rules -------------------------------------------------------------------------------------------------------------------------
    _m("D01", "models.py", "if unmeasured != (self.reason_code is not None):", "if unmeasured and self.reason_code is None:",
       "a measured row may carry a reason code"),
    _m("D02", "models.py", 'if self.status == "BLOCKED" and self.reason_code != "LABELS_UNOBTAINABLE":',
       'if self.status == "BLOCKED" and self.reason_code is None:',
       "a BLOCKED row may carry any reason code"),
    _m("D03", "models.py", "ids = [r.criterion_id for r in self.rows]\n        if len(set(ids)) != len(ids):",
       "ids = [r.criterion_id for r in self.rows]\n        if len(set(ids)) < len(ids) - 1:", "one duplicated criterion id is accepted in a verdict"),
    _m("D04", "models.py", "if self.verdict != rules.decide((r.as_tuple()[1:] for r in self.rows), self.golden_diff.changed_unattributed):", "if False:",
       "a verdict that disagrees with the SL10 rules is accepted"),
    _m("D05", "models.py", "if abs(self.shift_check.overlap_share_difference - expected) > 1e-9:",
       "if abs(self.shift_check.overlap_share_difference - expected) > 1e-3:",
       "the overlap-share difference may be off by a thousandth"),
    _m("D06", "models.py", 'if not any("ece" in m.metric.lower() for m in self.stratified_metrics):',
       'if not any("ece" in m.metric for m in self.stratified_metrics):',
       "an ECE metric written in capitals is not found"),
)


def apply_mutant(mutant: Mutant, text: str) -> str:
    """The module text with the mutant in place; refuses text that does not hold `old` exactly once."""
    if text.count(mutant.old) != 1:
        raise ValueError(f"{mutant.mutant_id}: the text to replace occurs {text.count(mutant.old)} times in {mutant.module}, not once")
    return text.replace(mutant.old, mutant.new)


def table_problems(source_dir: Optional[Path] = None) -> list[str]:
    """Problems with the mutant table itself: duplicate ids, text that is not unique, no change, or a module that no longer compiles."""
    base = Path(source_dir) if source_dir is not None else SOURCE
    problems: list[str] = []
    seen: set[str] = set()
    for mutant in MUTANTS:
        if mutant.mutant_id in seen:
            problems.append(f"{mutant.mutant_id}: id used twice")
        seen.add(mutant.mutant_id)
        if mutant.old == mutant.new:
            problems.append(f"{mutant.mutant_id}: the mutant changes nothing")
            continue
        path = base / mutant.module
        if not path.is_file():
            problems.append(f"{mutant.mutant_id}: {mutant.module} not found")
            continue
        text = path.read_text(encoding="utf-8")
        try:
            mutated = apply_mutant(mutant, text)
            compile(mutated, mutant.module, "exec")
        except (ValueError, SyntaxError) as exc:
            problems.append(f"{mutant.mutant_id}: {exc}")
    return problems


def classify(returncode: Optional[int]) -> str:
    """KILLED when pytest reports failing tests (exit code 1), SURVIVED when it is green (0), TIMEOUT when it did not end, else ERROR (not counted)."""
    if returncode is None:
        return "TIMEOUT"
    if returncode == 0:
        return "SURVIVED"
    return "KILLED" if returncode == 1 else "ERROR"


FAILED_LINE = re.compile(r"^FAILED (\S+)", re.M)
SUMMARY_LINE = re.compile(r"^(\d+ (?:passed|failed)[^\n]*)$", re.M)


def first_failure(output: str) -> str:
    """The first failing test named in pytest's short summary, or an empty string."""
    found = FAILED_LINE.search(output)
    return found.group(1) if found else ""


def prepare(work: Path) -> Path:
    """Copy the package (sources, tests, conftest, tools) and link the sibling schema package under `work`; returns the package copy."""
    target = work / "packages" / "genoarch_qa"
    target.mkdir(parents=True)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", ".hypothesis", ".pytest_cache", ".ruff_cache")
    for name in ("genoarch_qa", "tests", "tools"):
        shutil.copytree(ROOT / name, target / name, ignore=skip)
    for name in ("conftest.py", "pyproject.toml", "README.md"):
        shutil.copy2(ROOT / name, target / name)
    os.symlink(SIBLING, work / "packages" / "genoarch_schema")
    return target


def run_suite(package: Path, timeout: float) -> tuple[Optional[int], str, float]:
    """Run the package tests in the copy, stopping at the first failure, with low priority. Returns (exit code or None on timeout, output, seconds)."""
    command = [sys.executable, "-B", "-m", "pytest", "tests", "-x", "-q", "--tb=no", "-rf", "-p", "no:cacheprovider", "--no-header"]
    command += ["--ignore=" + name for name in IGNORED_TESTS]
    if shutil.which("nice"):
        command = ["nice", "-n", "10", *command]
    env = {key: value for key, value in os.environ.items() if key not in ("GENOARCH_SPEC_DIR", "GENOARCH_QA_REGEN")}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"})
    started = time.monotonic()
    try:
        done = subprocess.run(command, cwd=package, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return None, "", time.monotonic() - started
    return done.returncode, done.stdout + done.stderr, time.monotonic() - started


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the self-check and print one line per mutant and the totals."""
    parser = argparse.ArgumentParser(description="seeded-mutation self-check of the genoarch_qa tests")
    parser.add_argument("--list", action="store_true", help="list the mutants and exit")
    parser.add_argument("--only", default="", help="comma-separated mutant ids")
    parser.add_argument("--timeout", type=float, default=300.0, help="seconds allowed per suite run")
    args = parser.parse_args(argv)
    if args.list:
        for mutant in MUTANTS:
            print(f"{mutant.mutant_id}  {mutant.module:<15} {mutant.what}")
        return 0
    problems = table_problems()
    if problems:
        print("the mutant table does not match the sources:")
        for problem in problems:
            print("  " + problem)
        return 2
    wanted = {part.strip() for part in args.only.split(",") if part.strip()}
    chosen = [m for m in MUTANTS if not wanted or m.mutant_id in wanted]
    if not chosen:
        print("no mutant matches --only")
        return 2
    counts = {"KILLED": 0, "SURVIVED": 0, "TIMEOUT": 0, "ERROR": 0}
    survivors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="genoarch_qa_selfcheck_") as tmp:
        package = prepare(Path(tmp))
        code, output, seconds = run_suite(package, args.timeout)
        summary = SUMMARY_LINE.findall(output)
        print(f"baseline: {summary[-1] if summary else 'no summary'} (exit {code}, {seconds:.1f} s)", flush=True)
        if code != 0:
            print("the unmutated copy is not green; no mutant was run")
            return 2
        for mutant in chosen:
            path = package / "genoarch_qa" / mutant.module
            original = path.read_text(encoding="utf-8")
            try:
                path.write_text(apply_mutant(mutant, original), encoding="utf-8")
                code, output, seconds = run_suite(package, args.timeout)
            finally:
                path.write_text(original, encoding="utf-8")
            outcome = classify(code)
            counts[outcome] += 1
            if outcome != "KILLED":
                survivors.append(mutant.mutant_id + " (" + outcome + ")")
            by = first_failure(output)
            print(f"{outcome:<8} {mutant.mutant_id} {mutant.module:<15} {mutant.what}" + (f"  <- {by}" if by else "") + f"  ({seconds:.1f} s)", flush=True)
    total = len(chosen)
    rate = counts["KILLED"] / total
    print(f"killed {counts['KILLED']} of {total} mutants ({rate:.0%}); survived {counts['SURVIVED']}; timeout {counts['TIMEOUT']}; error {counts['ERROR']}")
    if survivors:
        print("not killed: " + ", ".join(survivors))
    return 0 if rate >= THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
