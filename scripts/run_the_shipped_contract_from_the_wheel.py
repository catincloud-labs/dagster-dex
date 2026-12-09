# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Run the shipped contract from the built wheel, outside the source tree (#186).

Every other run of `dagster_dex.conformance` in this repository installs the
tree editable and runs from `tests/`. An implementer does neither: the package
is an install, and the test module is theirs. So this copies
`scripts/a_format_outside_the_tree.py` into an empty directory, runs pytest on
it there with the interpreter it was started with, and reads each test's
outcome out of a JUnit report rather than trusting the exit code.

**Isolation is measured in the run it vouches for.** A probe and the pytest
run both start as `python -I` from the same empty directory, so neither sees
the current directory, user site or a PYTHON* variable. The probe reports
where the package, the contract and `dagster_dex.planted` import from, which
distribution file was installed, and the test names each installed contract
defines; a module imported from the source tree is red.

**The refusing arm is read first, and a passing arm is not reported until it
holds.** Every class has to run exactly the tests its installed contract
defines. Each planted defect has to fail exactly the tests it is built to
fail, with the kind of error it is built to raise, and pass every other one. A
defect that stops failing, or starts failing elsewhere, is red; so is a
module that fails to import, which is how a wheel missing `conformance.py` or
`planted.py` shows. Then the passing arm: every test of this package's own
format passes.

Run it from the repository root after `uv build`, with no engine installed.
In Git Bash, as `publish.yml` runs it:

    uv run --no-project --with "./$(ls dist/*.whl)" --with pytest==8.4.1 \\
      python scripts/run_the_shipped_contract_from_the_wheel.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
MODULE = REPO / "scripts" / "a_format_outside_the_tree.py"

#: The classes wired to the tier-2 contract, and those wired to tier 3.
TIER_TWO = (
    "TestDagsterProject",
    "TestSourceBlindProject",
    "TestRaisingProject",
    "TestDataTestsBlindProject",
    "TestArgumentsBlindProject",
)
TIER_THREE = (
    "TestEditableDagsterProject",
    "TestConfirmBlindProject",
    "TestHalfRefusingProject",
    "TestCreateBlindProject",
    "TestPrefixMatchingProject",
)
PASSING = ("TestDagsterProject", "TestEditableDagsterProject")

#: What each planted defect fails, and how the failure's message begins, which
#: names the kind of error. Everything else in its class must pass. These are
#: the sets `PLANTED` (tier 2) and `PLANTED_WRITE` (tier 3) in
#: `tests/test_conformance.py` hold against the working tree; both go red if a
#: defect's behaviour moves. This is a copy kept on purpose, so the run from the
#: wheel reads none of the tree's test files. `tests/test_conformance.py` holds
#: it equal to those two sets, and these lists to `dagster_dex.planted.__all__`
#: and to the classes `scripts/a_format_outside_the_tree.py` defines.
REFUSING = {
    "TestSourceBlindProject": {
        "test_gaining_an_external_source_is_visible_as_drift": "AssertionError",
        "test_repointing_a_source_to_another_schema_is_drift": "AssertionError",
    },
    "TestRaisingProject": {
        "test_malformed_input_never_raises": "yaml.",
        "test_malformed_input_is_explained_rather_than_silent": "yaml.",
    },
    # dbt's older spelling read alone (#115, #119), one spelling each.
    "TestDataTestsBlindProject": {
        "test_a_key_listed_under_data_tests_is_read": "AssertionError",
    },
    "TestArgumentsBlindProject": {
        "test_a_composite_key_with_its_columns_under_arguments_is_read": "AssertionError",
        "test_a_join_with_its_inputs_under_arguments_is_read": "AssertionError",
    },
    "TestConfirmBlindProject": {
        "test_an_unconfirmed_write_refuses_a_target_that_moved": "AssertionError",
        "test_the_outcome_reports_what_happened": "AssertionError",
        "test_one_conflict_refuses_the_clean_edit_beside_it": "AssertionError",
        "test_a_create_whose_target_now_exists_is_a_conflict": "AssertionError",
    },
    # The three write-path defects on record (#200), one test each.
    "TestHalfRefusingProject": {"test_one_conflict_refuses_the_clean_edit_beside_it": "AssertionError"},
    "TestCreateBlindProject": {"test_a_create_whose_target_now_exists_is_a_conflict": "AssertionError"},
    "TestPrefixMatchingProject": {
        "test_a_key_that_only_shares_a_prefix_with_the_surface_is_refused": "AssertionError",
    },
}

#: Run with the same interpreter, flags and directory as the pytest run.
PROBE = """
import importlib.metadata as md, json
import dagster_dex, dagster_dex.conformance as c, dagster_dex.planted
dist = md.distribution("dagster-dex")
print(json.dumps({
    "files": [m.__file__ for m in (dagster_dex, c, dagster_dex.planted)],
    "version": dist.version,
    "direct_url": json.loads(dist.read_text("direct_url.json") or "{}").get("url"),
    "tier_two": sorted(n for n in dir(c.FingerprintedProjectContract) if n.startswith("test_")),
    "tier_three": sorted(n for n in dir(c.EditableProjectContract) if n.startswith("test_")),
}))
"""

Outcome = tuple[str, str]  # (passed | failed | error | skipped, message)


def _isolated_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def _isolated(*args: str) -> list[str]:
    """``python -I``: no current directory, user site or PYTHON* variables."""

    return [sys.executable, "-I", *args]


def _probe(cwd: Path) -> dict[str, Any]:
    """Where the package imports from, what was installed, and the contract's tests."""

    done = subprocess.run(
        _isolated("-c", PROBE), cwd=cwd, env=_isolated_env(),
        capture_output=True, text=True, timeout=120,
    )
    if done.returncode != 0:
        raise SystemExit(f"FAIL: the installed package does not import:\n{done.stderr}")
    found: dict[str, Any] = json.loads(done.stdout)
    return found


def _run_pytest(cwd: Path, report: Path) -> int:
    # Flushed first, so this script's lines and pytest's stay in order in a log.
    sys.stdout.flush()
    done = subprocess.run(
        _isolated("-m", "pytest", MODULE.name, "-p", "no:cacheprovider", "-q", "-rfE",
                  "--tb=line", f"--junitxml={report}", f"--rootdir={cwd}"),
        cwd=cwd, env=_isolated_env(), timeout=600,
    )
    return done.returncode


def _outcome(case: ET.Element) -> Outcome:
    for kind in ("failure", "error", "skipped"):
        child = case.find(kind)
        if child is not None:
            label = {"failure": "failed"}.get(kind, kind)
            return label, child.get("message", "")
    return "passed", ""


def _outcomes(report: Path) -> dict[str, dict[str, Outcome]]:
    """``{class: {test: outcome}}``, with anything outside a class under ``""``."""

    by_class: dict[str, dict[str, Outcome]] = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        owner = case.get("classname", "").rpartition(".")[2]
        if not owner.startswith("Test"):
            owner = ""
        by_class.setdefault(owner, {})[case.get("name", "")] = _outcome(case)
    return by_class


def _check_shape(by_class: dict[str, dict[str, Outcome]], probe: dict[str, Any]) -> list[str]:
    """Every class ran exactly the tests its installed contract defines."""

    problems = [f"collected outside any class: {by_class['']}"] if "" in by_class else []
    contracts = {cls: probe["tier_two"] for cls in TIER_TWO}
    contracts.update({cls: probe["tier_three"] for cls in TIER_THREE})
    for cls, wanted in contracts.items():
        ran = set(by_class.get(cls, {}))
        if not wanted or ran != set(wanted):
            problems.append(f"{cls}: ran {len(ran)} of the contract's {len(wanted)} "
                            f"tests, differing on {sorted(ran ^ set(wanted))}")
    return problems


def _check_refusing(by_class: dict[str, dict[str, Outcome]]) -> list[str]:
    problems = []
    for cls, expected in REFUSING.items():
        for test, (outcome, message) in sorted(by_class.get(cls, {}).items()):
            if test in expected:
                if outcome != "failed" or not message.startswith(expected[test]):
                    problems.append(f"{cls}.{test}: expected to fail with "
                                    f"{expected[test]!r}, was {outcome}: {message[:200]}")
                else:
                    print(f"  red, as built   {cls}.{test}")
            elif outcome != "passed":
                problems.append(f"{cls}.{test}: expected to pass, was {outcome}: {message[:200]}")
        missing = set(expected) - set(by_class.get(cls, {}))
        problems.extend(f"{cls}.{test}: never ran" for test in sorted(missing))
    return problems


def _check_passing(by_class: dict[str, dict[str, Outcome]]) -> list[str]:
    problems = []
    for cls in PASSING:
        results = by_class.get(cls, {})
        bad = {t: o for t, o in results.items() if o[0] != "passed"}
        problems.extend(f"{cls}.{t}: {o[0]}: {o[1][:200]}" for t, o in sorted(bad.items()))
        if not bad:
            print(f"  green           {cls}: {len(results)} tests")
    return problems


def _fail(stage: str, problems: list[str]) -> None:
    print(f"FAIL ({stage}):")
    for problem in problems:
        print(f"  {problem}")
    raise SystemExit(1)


def main() -> None:
    with tempfile.TemporaryDirectory() as scratch:
        cwd = Path(scratch)
        shutil.copy(MODULE, cwd / MODULE.name)
        probe = _probe(cwd)
        inside = [f for f in probe["files"] if Path(f).resolve().is_relative_to(REPO)]
        if inside:
            _fail("isolation", [f"imported from the source tree: {f}" for f in inside])
        print(f"dagster-dex {probe['version']}, installed from {probe['direct_url']}")
        print("the package resolves from the install:")
        for f in probe["files"]:
            print(f"  {f}")

        report = cwd / "report.xml"
        code = _run_pytest(cwd, report)
        if not report.is_file():
            _fail("collection", [f"pytest exited {code} and wrote no report"])
        by_class = _outcomes(report)

    print("\nshape:")
    if problems := _check_shape(by_class, probe):
        _fail("shape", problems)
    print(f"  {len(by_class)} classes, each running every test of its installed contract")

    print("\nrefusing arm, read first:")
    if problems := _check_refusing(by_class):
        _fail("refusing arm", problems)
    if code != 1:
        _fail("refusing arm", [f"pytest exited {code}, where failing tests exit 1"])

    print("\npassing arm:")
    if problems := _check_passing(by_class):
        _fail("passing arm", problems)
    print("\nOK: each planted defect fails exactly its own tests; this format passes.")


if __name__ == "__main__":
    main()
