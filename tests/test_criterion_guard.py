# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The criterion guard, proved able to fail before it is trusted to pass.

A guard that has silently stopped detecting anything passes every run, which is
the one failure mode it cannot observe about itself. `conftest.py` turns a
skipped conformance assertion into a failure; this file drives it and checks
that it does, in a temporary directory, as a subprocess.

**Four arms, and each one exists because the other three would pass without it:**

- **loud** - a skipped criterion test fails the run, and the node id *and its
  reason* reach the output. Without this the guard could be a no-op.
- **quiet** - the same file, with the variable unset, passes. Without this a
  guard that failed everything would satisfy the loud arm and be useless at a
  developer's desk, where a skip is the correct behaviour.
- **empty** - a marked file collecting nothing fails. This is the arm that
  replaces the assertion count: a green run over zero tests is the shape the
  count was watching for.
- **wiring** - the real contract file still carries the marker. Without this,
  a typo in the marker name disarms every arm above while all of them stay
  green, because they supply their own marker.

**A second control sits beside the four: the arming.** The guard fires only
where the workflows set the variable, so the cases at the foot of this file
count where they set it, hold every step that runs the contract file to
setting it, and refuse a second `DEX_UPSTREAM_` name in a workflow, which is
how a misspelling would look (#249, rulings 1.3 and 7.6). The last one lists
every tracked file that names the variable, so a rename in `conftest.py` is
red against each file still naming the old one (#299). They read files and
run nothing.

**The real `conftest.py` is copied in, never re-implemented.** A test that
asserts against its own copy of the logic proves the copy works and says nothing
about the file CI loads. That is the same principle the vendored-guard
comparison rests on, applied to a test rather than to a script.

Engine-free and orchestrator-free: it runs `sys.executable -m pytest` on a
throwaway directory, so it belongs in the control step with everything else.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from conftest import REQUIRED_ENV

HERE = Path(__file__).resolve().parent
CONFTEST = HERE / "conftest.py"
CONTRACT_FILE = HERE / "test_upstream_contract.py"

_MARKED_SKIP_AND_PASS = '''
import pytest

pytestmark = pytest.mark.criterion


def test_one_is_skipped():
    pytest.skip("a hook returned None, so a declared composite key went unchecked")


def test_two_passes():
    assert True
'''

_MARKED_BUT_EMPTY = '''
import pytest

pytestmark = pytest.mark.criterion

# Deliberately no test. This is what a renamed, emptied or wholly filtered
# contract file looks like from outside, and it must not read as success.
'''

#: A marked test sits beside the unmarked skip DELIBERATELY. Without it the
#: collected set is empty and the zero-collected arm fires, so the run would go
#: red for the right reason and tell us nothing about scoping - two properties
#: tested at once, which is one too many. The marked test makes the criterion
#: genuinely present, leaving the unmarked skip as the only thing under test.
_UNMARKED_SKIP_BESIDE_A_MARKED_PASS = '''
import pytest


def test_an_ordinary_skip_is_nobody_s_business():
    pytest.skip("not a criterion assertion; this is the arm that must NOT fire")


@pytest.mark.criterion
def test_the_criterion_itself_is_present_and_passes():
    assert True
'''


def _run(tmp_path: Path, body: str, *, required: bool) -> subprocess.CompletedProcess[str]:
    """Run pytest over a one-file suite that loads the REAL conftest."""

    shutil.copy(CONFTEST, tmp_path / "conftest.py")
    (tmp_path / "test_sample.py").write_text(body, encoding="utf-8")

    env = dict(os.environ)
    if required:
        env["DEX_UPSTREAM_CONTRACT_REQUIRED"] = "1"
    else:
        env.pop("DEX_UPSTREAM_CONTRACT_REQUIRED", None)

    return subprocess.run(
        [sys.executable, "-m", "pytest", str(tmp_path), "-p", "no:cacheprovider", "-q"],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(tmp_path),
    )


def test_the_loud_arm_a_skipped_criterion_assertion_fails_the_run(tmp_path):
    result = _run(tmp_path, _MARKED_SKIP_AND_PASS, required=True)

    assert result.returncode != 0, (
        "a skipped criterion assertion left the run green:\n" + result.stdout
    )
    assert "test_one_is_skipped" in result.stdout, result.stdout
    # The reason is the useful half. Upstream's skip reasons name the assertion
    # that went unchecked, so a failure printing only node ids would send a
    # reader to rediscover what the run already knew.
    assert "went unchecked" in result.stdout, result.stdout


def test_the_quiet_arm_the_same_file_passes_without_the_variable(tmp_path):
    """Without this, a guard that failed unconditionally would look correct.

    It is also the behaviour a developer without the extra depends on: there,
    skipping is right, and only CI is entitled to call a skip a failure.
    """

    result = _run(tmp_path, _MARKED_SKIP_AND_PASS, required=False)

    assert result.returncode == 0, (
        "the guard fired with the variable unset:\n" + result.stdout + result.stderr
    )


def test_the_empty_arm_a_marked_file_collecting_nothing_fails(tmp_path):
    """This arm is what replaces the assertion count.

    A criterion that collected nothing and a criterion that collected everything
    are the same colour from outside, and the count used to be the only thing
    that told them apart.
    """

    result = _run(tmp_path, _MARKED_BUT_EMPTY, required=True)

    assert result.returncode != 0, (
        "a criterion that collected nothing reported success:\n" + result.stdout
    )
    assert "no test carrying" in result.stdout, result.stdout


def test_an_unmarked_skip_does_not_fire_the_guard(tmp_path):
    """The scoping arm.

    `publish.yml` runs the WHOLE suite with the variable set, and
    `test_ascii_only.py` carries a legitimate `skipif`. A run-scoped guard would
    fail on it, so this pins that the marker is doing the scoping.

    **The fixture carries a marked passing test beside the unmarked skip, and
    the first draft did not.** Without it the run collected no criterion at all,
    the zero-collected arm fired, and the assertion went red over something it
    was not written to check - a fixture that made two arms overlap rather than
    a guard that misbehaved. Found by running it.
    """

    result = _run(tmp_path, _UNMARKED_SKIP_BESIDE_A_MARKED_PASS, required=True)

    assert result.returncode == 0, (
        "an ordinary skip outside the criterion fired the guard:\n" + result.stdout
    )


def test_the_contract_file_still_carries_the_marker():
    """The wiring arm, and the one that closes the guard's own blind spot.

    Every arm above supplies its own marker, so a typo in the real file - or a
    later edit dropping the line - disarms the guard while leaving this whole
    file green. Reading the source is crude and it is the only check that sees
    that case without importing the engine.
    """

    source = CONTRACT_FILE.read_text(encoding="utf-8")

    assert "pytest.mark.criterion" in source, (
        "tests/test_upstream_contract.py no longer carries the criterion marker, "
        "so conftest.py is watching nothing. Restore it, or move this guard."
    )


def test_the_marker_is_registered():
    """The marker the guard keys on is registered.

    `--strict-markers` in `pyproject.toml` makes a used, unregistered marker an
    error (#249, ruling 5.2), so this registration is what lets the contract
    file carrying the marker be collected at all.
    """

    import tomllib

    pyproject = (HERE.parent / "pyproject.toml").read_bytes()
    markers = tomllib.loads(pyproject.decode("utf-8"))["tool"]["pytest"]["ini_options"]["markers"]

    assert any(m.startswith("criterion") for m in markers), markers


if sys.version_info < (3, 11):  # pragma: no cover - exercised only at the floor
    # `tomllib` arrived in 3.11 and this package's floor is 3.10, so the
    # registration check cannot run there. Skipping the one assertion is right;
    # skipping it silently is not, which is why the reason names the floor.
    test_the_marker_is_registered = pytest.mark.skip(  # noqa: F811
        reason="tomllib needs 3.11; the marker registration is checked on newer runners"
    )(test_the_marker_is_registered)


#: Where the workflows set the variable, per file (#249, rulings 1.3 and 7.6).
#: A step that runs the contract or the suite without it reads a missing
#: contract as a skip, and a skipped criterion as a pass, while the step stays
#: green, so a setting dropped or misspelt disarms this guard where nothing
#: else would see it. Two in `checks.yml`, one in `publish.yml`, and one in
#: `upstream main`. Which steps must carry it is the next case's, not this map's.
SET_IN_WORKFLOWS: dict[str, int] = {
    ".github/workflows/checks.yml": 2,
    ".github/workflows/publish.yml": 1,
    ".github/workflows/upstream-main.yml": 1,
}

WORKFLOWS = HERE.parent / ".github" / "workflows"


def _workflow_files() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])


def _env_values(document: dict, name: str) -> list[object]:
    """The value of every setting of ``name`` in a workflow's `env` blocks:
    the workflow's own, each job's and each step's."""

    blocks = [document.get("env") or {}]
    for job in (document.get("jobs") or {}).values():
        blocks.append(job.get("env") or {})
        blocks.extend(step.get("env") or {} for step in job.get("steps") or [])
    return [block[name] for block in blocks if name in block]


def test_the_workflows_set_the_variable_where_this_test_thinks_they_do():
    """Per file, both ways, and each setting to the one value the guard reads.

    The name is read from `conftest.py`, the guard's own, never written here.
    A setting to anything but `"1"` leaves the guard as unarmed as no setting.
    """

    found: dict[str, int] = {}
    wrong: list[str] = []
    for path in _workflow_files():
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        values = _env_values(document, REQUIRED_ENV)
        if values:
            found[path.relative_to(HERE.parent).as_posix()] = len(values)
        wrong.extend(f"{path.name}: {v!r}" for v in values if v != "1")

    assert found == SET_IN_WORKFLOWS, (
        f"the workflows set {REQUIRED_ENV} in different places.\n"
        f"  expected: {SET_IN_WORKFLOWS}\n  actual:   {found}\n"
        "A step that runs the upstream contract without it passes over a "
        "missing contract and a skipped criterion. Update the map in the same "
        "change that adds or removes a setting, and say why."
    )
    assert not wrong, f"{REQUIRED_ENV} is set to something other than \"1\": {wrong}"


CONTRACT = "tests/test_upstream_contract.py"


def _runs_the_contract(run: str) -> bool:
    """Whether a `run:` script's pytest call collects the contract file: by
    naming it, or by naming `tests` without `--ignore`-ing it."""

    flat = " ".join(run.replace("\\\n", " ").split())
    for call in re.findall(r"-m pytest ([^|;&]*)", flat):
        args = call.split()
        if CONTRACT in args or ("tests" in args and f"--ignore={CONTRACT}" not in args):
            return True
    return False


def test_every_step_that_runs_the_contract_sets_the_variable():
    """The count above is per file, so a setting moved to another step of the
    same workflow keeps it green while the contract step runs unarmed (the
    cold review of #295, finding 1). This holds the placement: every step whose
    pytest call collects the contract file sets the variable to `"1"`, in its
    own `env`, its job's or its workflow's, or as a prefix on the command.
    """

    steps: list[str] = []
    unarmed: list[str] = []
    for path in _workflow_files():
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        outer = document.get("env") or {}
        for job_name, job in (document.get("jobs") or {}).items():
            for step in job.get("steps") or []:
                run = step.get("run") or ""
                if not _runs_the_contract(run):
                    continue
                label = f"{path.name} {job_name}: {step.get('name')}"
                steps.append(label)
                env = {**outer, **(job.get("env") or {}), **(step.get("env") or {})}
                if env.get(REQUIRED_ENV) != "1" and f"{REQUIRED_ENV}=1" not in run:
                    unarmed.append(label)

    assert steps, "no workflow step runs the upstream contract file, which CI must"
    assert not unarmed, (
        f"these steps run {CONTRACT} without {REQUIRED_ENV}=1, so a missing "
        "contract skips and a skipped criterion passes:\n  " + "\n  ".join(unarmed)
    )


def test_no_workflow_names_another_dex_upstream_variable():
    """A misspelling is a second name, and it is refused (#249, ruling 7.6).

    `DEX_UPSTREAM_CONTRACT_REQUIRE` in a workflow sets a variable nothing
    reads, so the guard stays unarmed and the step stays green. The prefix is
    this package's own, so any other name under it in a workflow is one.
    """

    workflows = _workflow_files()
    others = sorted(
        f"{path.name}: {match}"
        for path in workflows
        for match in set(re.findall(r"DEX_UPSTREAM_\w*", path.read_text(encoding="utf-8")))
        if match != REQUIRED_ENV
    )

    assert workflows, f"no workflow found under {WORKFLOWS}"
    assert not others, (
        f"a workflow names a DEX_UPSTREAM_ variable other than {REQUIRED_ENV}, "
        "which nothing reads:\n  " + "\n  ".join(others)
    )


#: Every tracked file that names `REQUIRED_ENV`'s value, a name one file sets
#: and others read (#249, rulings 1.3 and 7.6; #299). The workflows set it, the
#: commands in `AGENTS.md` and `README.md` set it, and the rest name it. Listed
#: rather than written again, as `WRITES_NEWEST` in `tests/test_dbt_spelling.py`
#: lists the files naming the newest's variable, so a rename in
#: `tests/conftest.py` is red against every file here that still names the
#: old one.
NAMES_REQUIRED_ENV = {
    ".github/workflows/checks.yml", ".github/workflows/publish.yml",
    ".github/workflows/upstream-main.yml", "AGENTS.md", "README.md",
    "docs/design/verification.md", "pyproject.toml", "tests/conftest.py",
    "tests/test_criterion_guard.py", "tests/test_upstream_contract.py",
}
#: Files left out of the comparison on purpose, each with its reason.
NAMES_IT_AS_A_RECORD = {
    "CHANGELOG.md": "records what a release did under the name it had then, and a rename leaves history as it was",
}


def test_every_file_that_names_the_variable_names_it_as_conftest_does():
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=HERE.parent, capture_output=True, text=True, check=True
    ).stdout.split()
    assert "tests/conftest.py" in tracked, "git listed no tracked file"
    naming = {
        name
        for name in tracked
        if name not in NAMES_IT_AS_A_RECORD and REQUIRED_ENV in _text(HERE.parent / name)
    }
    assert naming == NAMES_REQUIRED_ENV, (
        f"the files naming {REQUIRED_ENV} differ from the list.\n"
        f"  named and not listed: {sorted(naming - NAMES_REQUIRED_ENV)}\n"
        f"  listed and not named: {sorted(NAMES_REQUIRED_ENV - naming)}"
    )


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
