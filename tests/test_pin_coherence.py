# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The engine version is named in many places, and nothing held them together.

Every `exmergo-dex-core` pin in this repository is a separate hand-maintained
string. They have agreed so far, which is not the same as anything checking that
they do. The failure this prevents is quiet and specific: bump the workflow and
miss the README, and the documented reproduction command installs a different
engine from the one CI proved the mapping against - so a reader following the
README verifies something nobody tested, and the difference is invisible from
either side.

**Two pins that DISAGREE ON PURPOSE, and the reason this is a test rather than a
lint.** `AGENTS.md` states the rule and then forbids the obvious fix:

    Published (pyproject.toml, the [dex] extra): a compatible-release range
    Tested (CI and the commands above): the same version, pinned exactly
    These disagree on purpose. ... Do not "fix" the mismatch by aligning them.

(Paraphrased rather than quoted with its version strings, and deliberately: a
verbatim quote here would BE a pin site, and this file would count itself. An
exemption would have hidden that instead of removing it, and an exempted file
and an unscanned one produce the same green.)

A checker that demanded one version everywhere would report the correct state of
this repository as a failure, and the first person to satisfy it would break the
plugin. So this asserts a RELATION rather than equality:

  - every exact pin names the same version;
  - every compatible-release pin shares that version's minor and does not float
    ahead of it.

That is what "they disagree on purpose" actually means, written as something
that runs. Aligning them still fails - `~=` and `==` are different operators and
the test reads them differently - and so does letting them drift apart.

**It holds no version literal.** There is nothing here to go stale, and a bump
never has to edit this file. Adding or removing a pin site does, which is the
point: `EXPECTED` is per-file, so a deleted pin cannot be masked by a duplicated
one somewhere else, and a file that stops being scanned fails rather than
quietly contributing nothing.

Engine-free and offline: it reads tracked files through `git ls-files`, so it
runs in the control step with everything else.

**The tool pins and the interpreters are held here too** (#249, rulings 7.2,
7.10 and 7.13). `sqlglot==`, `pytest==`, `dagster>=` and `pyyaml>=` are each
written in more than one file and move by hand or by a bot, so `EXPECTED`
counts their sites beside the engine's, and each is held to one version across
its sites, as the engine's exact pin is. The interpreters are a set rather than
one version: the classifiers, the floor of `requires-python` and the
`python-floor` matrix are compared, and every place a Python 3.1x minor is
written is counted per file. No version literal is written here for either: a
pin's version is read off its sites, and an interpreter is written only as the
number of its minor, a key of the count.
"""

from __future__ import annotations

import functools
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

#: Both operators, captured separately, because the whole point is that they are
#: allowed to differ and are not allowed to differ arbitrarily.
_PIN = re.compile(r"exmergo-dex-core(?:\[[^\]]*\])?\s*(==|~=)\s*([0-9][^\s\"',\]`]*)")

#: The tool pins counted beside the engine's, each a package and an operator
#: (#249, rulings 7.10 and 7.13). A spelling outside this set is not counted:
#: `pytest>=` in the `[test]` extra and `pyyaml==` in a vendored requirements
#: file each have one home, and so has `mypy==`, whose two other mentions are
#: comments recording a past measurement (ruling 7.13).
_TOOLS = ("sqlglot==", "pytest==", "dagster>=", "pyyaml>=")

#: A package name and an operator, matched without regard to case, since a
#: resolver reads `PyYAML>=` and `pyyaml>=` alike, and with or without an extra,
#: as `_PIN` reads the engine's. Not preceded by a word character, a dot or a
#: hyphen, so `dagster-dex` is never `dagster`.
_TOOL_PIN = re.compile(
    r"(?<![\w.-])(sqlglot|pytest|dagster|pyyaml)(?:\[[^\]]*\])?\s*(==|>=)\s*"
    r"([0-9]+(?:\.[0-9A-Za-z]+)*)",
    re.IGNORECASE,
)

#: Per-file counts, deliberately not a global total. A global count lets a pin
#: deleted from the workflow be masked by one added to a document, which is the
#: shape that makes a coherence check feel fine while covering less.
#:
#: These are counts of pin SITES, not versions, so an ordinary version bump does
#: not touch this map. A change here means a command was added or removed, which
#: is a thing worth reviewing on its own.
#: Keyed by OPERATOR as well as by file, which a plain count is not. Counting
#: alone cannot see the one change AGENTS.md warns about most loudly - aligning
#: the published range to the tested pin leaves every count identical and only
#: the operator moves. Found by mutation: an earlier version of this file counted
#: sites, checked that both operators appeared SOMEWHERE, and passed that
#: mutation, because two of the three compatible-release strings are prose and
#: prose kept the operator alive after the guarantee had gone.
#:
#: Each key is a package and its operator, so the engine's two operators stay
#: two keys. The comments beside each file are about its engine sites; the tool
#: pins (`_TOOLS`) are counted in the same entry, mostly in the same commands,
#: so a command added or removed moves every count it carries at once.
EXPECTED: dict[str, dict[str, int]] = {
    ".github/dependabot.yml": {"exmergo-dex-core~=": 1, "pyyaml>=": 1},
    # Three as of the whole-loop example: the suite step, the upstream-contract
    # step, and the step that runs `examples/walk_the_whole_loop.py`. That last
    # one installs the orchestrator, the engine and DuckDB together, which no
    # other `suite` step does, so it carries its own engine pin rather than
    # inheriting one. (`engine-ends`' declared-key checks step installs all
    # three too, with the engine as a matrix expression, which is not a pin.)
    ".github/workflows/checks.yml": {
        "exmergo-dex-core==": 3,
        "sqlglot==": 6,
        "pytest==": 5,
        "dagster>=": 4,
    },
    # One: the dbt checks against dbt's newest (#257) run at the tested pin,
    # so a red there is dbt's and never the engine's.
    ".github/workflows/dbt-newest.yml": {
        "exmergo-dex-core==": 1,
        "sqlglot==": 1,
        "pytest==": 1,
    },
    # Three: the suite step, and the two end-to-end steps that drive dex through
    # the built wheel - one for the read path, one for the write path. Each was
    # added after this guard existed and caught on its first run, which is the
    # per-file map earning its keep twice.
    ".github/workflows/publish.yml": {
        "exmergo-dex-core==": 3,
        "sqlglot==": 3,
        "pytest==": 3,
    },
    # None of the engine: `upstream main` installs dex-core from a git URL,
    # which is not a pin. Its tool pins are the suite's.
    ".github/workflows/upstream-main.yml": {"sqlglot==": 1, "pytest==": 1},
    # Six commands plus the "Tested" line in the two-pins section. That line
    # named the version without naming the package until the 1.6.5 bump, which
    # put the one sentence stating the tested version outside this scan. The
    # fourth and fifth commands are the two drivers', in the section on them;
    # the read driver's arrived on 2026-10-30 from CONTRIBUTING.md, which held
    # five pins in copies of these commands until it linked here instead. The
    # sixth, `dbt newest`'s reproduction (#257), runs the dbt checks against
    # dbt's newest at the tested pin.
    "AGENTS.md": {
        "exmergo-dex-core==": 7,
        "exmergo-dex-core~=": 1,
        "sqlglot==": 8,
        "pytest==": 5,
        "dagster>=": 4,
    },
    # Four `==` and one `~=`: three runnable commands, plus the two-pins
    # paragraph, which named both versions without naming the package until
    # 2026-08-15 and so stated the tested version from outside this scan. It
    # went stale at the 1.6.5 bump exactly as AGENTS.md's own note predicted,
    # and the guard passed the whole time. The `~=` here is the published range
    # restated in prose; it is in scope so the minor-alignment arm reads it.
    # The third command is the whole loop's, on the README's first screen
    # (#109), placed above the output it quotes so a reader can re-run it.
    "README.md": {
        "exmergo-dex-core==": 4,
        "exmergo-dex-core~=": 1,
        "sqlglot==": 3,
        "pytest==": 3,
        "dagster>=": 1,
    },
    # One: the whole loop's command, in the design document's last section, as
    # the README gives it. A reader running it there is running the README's.
    "docs/design/dagster-to-dex.md": {
        "exmergo-dex-core==": 1,
        "sqlglot==": 2,
        "dagster>=": 2,
    },
    # None of the engine: the guide's command runs the second format's test
    # file, which needs pytest and no engine.
    "docs/design/implementing-a-format.md": {"pytest==": 1},
    # The published guarantee. This one entry is the reason the map is keyed by
    # operator: `==` here would be a different promise to every consumer's
    # resolver, with no count anywhere changing to show it.
    "pyproject.toml": {"exmergo-dex-core~=": 1, "dagster>=": 1, "pyyaml>=": 1},
    # The by-hand command in each end-to-end driver's docstring. Runnable
    # commands, so they are held like every other one: a reader who runs one
    # against a different engine than CI does is not reproducing CI.
    # The whole-loop example names the engine in its own run command, the same
    # way the two drivers do. It is the example AND the CI step, so the command
    # in its docstring has to be the command CI runs - a reader running it
    # against a different engine is not reproducing CI.
    "examples/walk_the_whole_loop.py": {
        "exmergo-dex-core==": 1,
        "sqlglot==": 1,
        "dagster>=": 1,
    },
    "scripts/drive_dex_against_the_wheel.py": {"exmergo-dex-core==": 1, "sqlglot==": 1},
    "scripts/drive_the_write_path_against_the_wheel.py": {
        "exmergo-dex-core==": 1,
        "sqlglot==": 1,
    },
    # None of the engine. The other examples name the orchestrator in their run
    # commands; the declared-key checks example names the engine by its extra,
    # `.[dex]`, which is a range, not a pin.
    "examples/reduce_asset_graph.py": {"dagster>=": 1},
    "examples/run_declared_key_checks.py": {"sqlglot==": 1, "dagster>=": 1},
    "examples/write_project_artifact.py": {"dagster>=": 1},
    # The by-hand command in its docstring runs the shipped contract with pytest
    # and no engine pin of its own.
    "scripts/run_the_shipped_contract_from_the_wheel.py": {"pytest==": 1},
}


def _tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line for line in result.stdout.splitlines() if line]


@functools.lru_cache(maxsize=1)
def _texts() -> tuple[tuple[str, str], ...]:
    """Every tracked file that reads as text, with its path, read once."""

    found: list[tuple[str, str]] = []
    for name in _tracked_files():
        path = REPO_ROOT / name
        if not path.is_file():
            continue
        try:
            found.append((name, path.read_text(encoding="utf-8")))
        except (UnicodeDecodeError, OSError):
            continue
    return tuple(found)


def _pins() -> dict[str, list[tuple[str, str]]]:
    """Every pin in every tracked file, keyed by path.

    Scans everything rather than only the files in `EXPECTED`, so a pin added to
    a file nobody thought to list is found. A scan restricted to its own
    allowlist can only ever confirm what it already knew.
    """

    found: dict[str, list[tuple[str, str]]] = {}
    for name, text in _texts():
        matches = [(m.group(1), m.group(2)) for m in _PIN.finditer(text)]
        if matches:
            found[name] = matches
    return found


def _tool_pins() -> dict[str, list[tuple[str, str]]]:
    """Every tool pin in `_TOOLS`, as (spelling, version), keyed by path.

    The same whole-tree scan as `_pins`, for the same reason.
    """

    found: dict[str, list[tuple[str, str]]] = {}
    for name, text in _texts():
        matches = [
            (m.group(1).lower() + m.group(2), m.group(3))
            for m in _TOOL_PIN.finditer(text)
        ]
        kept = [(spelling, version) for spelling, version in matches if spelling in _TOOLS]
        if kept:
            found[name] = kept
    return found


def test_every_expected_file_exists_and_still_carries_pins():
    """A missing file is a failure, never a skip.

    A checker that silently scans nothing exits zero and reads as "all clear",
    which is the one outcome it must not be able to produce.
    """

    missing = [name for name in EXPECTED if not (REPO_ROOT / name).is_file()]
    assert not missing, (
        f"files named in EXPECTED do not exist: {missing}. If a file was renamed "
        "or removed, move its entry in the same change rather than leaving a "
        "scan that covers nothing."
    )


def test_the_pin_sites_are_where_this_test_thinks_they_are():
    """Per-file counts, in both directions.

    The second direction is the one that rots: a pin added to a file not in
    `EXPECTED` is a site nothing holds, and it would otherwise be found only by
    the bump that gets it wrong.
    """

    actual: dict[str, Counter[str]] = {}
    for name, matches in _pins().items():
        actual.setdefault(name, Counter()).update(
            f"exmergo-dex-core{operator}" for operator, _ in matches
        )
    for name, matches in _tool_pins().items():
        actual.setdefault(name, Counter()).update(spelling for spelling, _ in matches)
    found = {name: dict(counts) for name, counts in actual.items()}

    assert found == EXPECTED, (
        "the pin sites have changed, by file and by package and operator.\n"
        f"  expected: {dict(sorted(EXPECTED.items()))}\n"
        f"  actual:   {dict(sorted(found.items()))}\n"
        "Update EXPECTED in the same change that adds, removes or re-operators a "
        "pin, and say in the commit why it moved. If an operator changed in "
        "`pyproject.toml`, read the 'two pins' section of AGENTS.md first: that "
        "one is a promise to every consumer's resolver, not a local preference."
    )


def test_every_exact_pin_names_one_version():
    """The plain half. Nine or so strings, all of which must say the same thing."""

    exact = {
        version
        for matches in _pins().values()
        for operator, version in matches
        if operator == "=="
    }

    assert len(exact) == 1, (
        f"exact pins disagree about the engine version: {sorted(exact)}. CI, the "
        "release workflow and every documented reproduction command install the "
        "same engine, or the command a reader runs is not the command that was "
        "proved."
    )


@pytest.mark.parametrize("spelling", _TOOLS)
def test_every_tool_pin_names_one_version(spelling: str):
    """Each tool pin says the same thing at every site (#249, ruling 7.13).

    The count above sees a site added or removed, never one whose version
    moved, so without this a bump to one copy would read green. A Dependabot
    pull request that moves one copy goes red here until the others move with
    it, which is the cost ruling 7.10 named.
    """

    versions = {
        version
        for matches in _tool_pins().values()
        for found, version in matches
        if found == spelling
    }

    assert len(versions) == 1, (
        f"the `{spelling}` pins disagree: {sorted(versions) or 'none found'}. "
        "Every command that installs it installs the same version, or the "
        "command a reader runs is not the command CI ran. Move every site in "
        "the same change; `EXPECTED` lists the files that carry one."
    )


def test_the_published_range_tracks_the_tested_version_without_being_aligned_to_it():
    """The half that encodes 'they disagree on purpose'.

    `~=X.Y.Z` means `>=X.Y.Z, ==X.Y.*`. Two things must hold, and neither is
    equality:

    - **Same minor.** If the tested version moved to a new minor and the
      published range did not, consumers resolve an engine the mapping was never
      checked against - and a minor is exactly where the danger has been
      observed, since 1.6.0 began resolving this entry-point group and the
      pointer failed on first contact.
    - **Floor at or below the tested version.** A floor ahead of what CI runs
      would mean the tested configuration is one this package refuses to install.

    Aligning the two operators does not satisfy this test; it fails
    `test_the_pin_sites_are_where_this_test_thinks_they_are` by changing the
    operator mix, and it is forbidden by AGENTS.md for a reason this test cannot
    restate without becoming a second copy of it.
    """

    pins = _pins()
    exact = {v for m in pins.values() for op, v in m if op == "=="}
    compatible = {v for m in pins.values() for op, v in m if op == "~="}

    assert exact, "no exact pin found at all; the tested version is unstated"
    assert compatible, "no compatible-release pin found; the published range is unstated"

    tested = _parse(next(iter(exact)))

    for raw in compatible:
        published = _parse(raw)
        assert published[:2] == tested[:2], (
            f"the published range ~={raw} and the tested pin =={next(iter(exact))} "
            "are on different minors. Consumers would resolve an engine the "
            "mapping was never checked against."
        )
        assert published <= tested, (
            f"the published floor ~={raw} is ahead of the tested pin "
            f"=={next(iter(exact))}, so the configuration CI proves is one this "
            "package refuses to install."
        )


def test_the_published_extra_is_a_range_and_the_tested_pin_is_exact():
    """The arm that catches somebody 'fixing' the mismatch, named where it lives.

    An earlier version of this test asked whether both operators appeared
    ANYWHERE in the repository, and a mutation aligning `pyproject.toml` to `==`
    sailed through it: two of the three compatible-release strings are prose, and
    prose kept the operator alive after the guarantee behind it had gone. A
    property asserted over a whole repository is not the same property asserted
    where it is load-bearing.

    So this names the two files that carry the actual promises:

    - `pyproject.toml` publishes a RANGE. An `==` there makes every dex-core
      release uninstallable beside this package until it re-releases, which
      inverts the dependency for a plugin whose host is the pinned thing.
    - the workflow pins EXACTLY. A `~=` there stops naming the version a claim
      was proved against, and "it passed against some 1.6.x" is not a claim.
    """

    pins = _pins()

    published = [op for op, _ in pins.get("pyproject.toml", [])]
    assert published == ["~="], (
        f"pyproject.toml's [dex] extra uses {published or 'no pin'} where a "
        "compatible-release range belongs. Read the 'two pins' section of "
        "AGENTS.md before changing this: it is a promise to every consumer's "
        "resolver, not a local preference."
    )

    tested = [op for op, _ in pins.get(".github/workflows/checks.yml", [])]
    assert tested and set(tested) == {"=="}, (
        f"the checks workflow uses {tested or 'no pin'} where an exact pin "
        "belongs. A demonstration should name the version it ran against."
    )


#: A Python 3.1x minor, not inside a longer version: a tool's `30.13.0` is not
#: an interpreter. A patch release, which `--python` accepts, is counted under
#: its minor. Only the minor's number is captured. No minor is written in this
#: file, which would count itself.
_MINOR = re.compile(r"(?<![0-9.])3\.(1[0-9])(?:\.[0-9]+)?(?![0-9]|\.[0-9])")

#: Left out of the interpreter count, with the reason. The changelog's entries
#: are records of their release: a floor raised later leaves an entry that
#: names the old one true, so its mentions are not statements of the set.
_NOT_STATEMENTS = frozenset({"CHANGELOG.md"})

#: Every place a Python 3.1x minor is written, per file and per minor (#249,
#: ruling 7.2): the `--python` sites, the classifiers, the matrix, and the
#: statements in prose. The set is claimed in all of them, and they move
#: together when an interpreter is added or the floor is raised, so a change
#: that moves one updates these counts in the same change.
#:
#: A superset, read by pattern rather than by meaning: a few mentions are facts
#: about Python rather than claims about this package (the minor `tomllib`
#: arrived in, a traceback's format in two vendored scripts). Telling them apart is a
#: reading, and a count is what replaces one; they are counted with the rest.
#:
#: Keyed by the minor after `3.`, as an integer, so this map writes no
#: interpreter and the scan of every tracked file does not count it.
EXPECTED_INTERPRETERS: dict[str, dict[int, int]] = {
    # The matrix, the `--python` sites (the cross-product cell and the coding
    # standard's floor), and the comments that state the set and the floor.
    # The one minor past the set is the comment naming the next to be claimed.
    ".github/workflows/checks.yml": {10: 12, 11: 4, 12: 1, 13: 5, 14: 1},
    # The cross-product cell, which moves with `engine-ends`.
    ".github/workflows/dbt-newest.yml": {13: 3},
    ".github/workflows/upstream-main.yml": {13: 3},
    "AGENTS.md": {10: 10, 11: 4, 12: 2, 13: 3},
    "README.md": {10: 2, 11: 1},
    "docs/design/dagster-to-dex.md": {13: 1},
    "docs/design/verification.md": {10: 9, 11: 3, 12: 2, 13: 8},
    "examples/run_declared_key_checks.py": {11: 1, 13: 2},
    # The floor, the classifiers, mypy's `python_version` and the comments on
    # them; the minor past the set is Dagster's own ceiling, quoted.
    "pyproject.toml": {10: 8, 11: 4, 12: 2, 13: 3, 15: 1},
    # Vendored copies, never edited here: a traceback's format, not a claim.
    "scripts/check_closing_keywords.py": {11: 1},
    "scripts/test_check_closing_keywords.py": {11: 1},
    "tests/test_criterion_guard.py": {10: 1, 11: 2},
}


def test_the_classifiers_the_floor_and_the_matrix_name_one_set_of_interpreters():
    """The three statements of the interpreters a resolver or CI reads (7.2).

    The classifiers say what the project page claims, `requires-python` what a
    resolver admits, and the `python-floor` matrix what CI runs. The matrix
    and the classifiers are one set, and the floor is that set's oldest. A
    classifier added without a matrix entry, or the floor raised in one place,
    goes red here.
    """

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    classifiers = re.findall(r'"Programming Language :: Python :: (3\.[0-9]+)"', pyproject)
    floor = re.findall(r'^requires-python\s*=\s*">=\s*(3\.[0-9]+)"', pyproject, flags=re.M)
    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    )
    matrix = [str(v) for v in workflow["jobs"]["python-floor"]["strategy"]["matrix"]["python"]]

    assert classifiers, "pyproject.toml names no `Programming Language :: Python :: 3.x`"
    assert len(floor) == 1, f"pyproject.toml's requires-python floor reads as {floor}"
    assert sorted(classifiers, key=_parse) == sorted(matrix, key=_parse), (
        f"the classifiers claim {classifiers} and the python-floor matrix runs "
        f"{matrix}. A claimed interpreter CI does not run is a claim nothing "
        "checks, and one CI runs and the page does not claim is unstated."
    )
    assert min(classifiers, key=_parse) == floor[0], (
        f"requires-python admits >={floor[0]} and the oldest classifier is "
        f"{min(classifiers, key=_parse)}. Raise or lower the floor in every "
        "place at once."
    )


def test_the_interpreters_are_written_where_this_test_thinks_they_are():
    """Per file and per minor, in both directions, as `EXPECTED` is."""

    found: dict[str, dict[int, int]] = {}
    for name, text in _texts():
        if name in _NOT_STATEMENTS:
            continue
        minors = Counter(int(minor) for minor in _MINOR.findall(text))
        if minors:
            found[name] = dict(minors)

    assert found == EXPECTED_INTERPRETERS, (
        "the places a Python minor is written have changed, by file and by "
        "minor.\n"
        f"  expected: {dict(sorted(EXPECTED_INTERPRETERS.items()))}\n"
        f"  actual:   {dict(sorted(found.items()))}\n"
        "Update EXPECTED_INTERPRETERS in the same change. If the set of "
        "interpreters moved, every file here states it: move them together."
    )


def _parse(version: str) -> tuple[int, ...]:
    """`1.6.4` to `(1, 6, 4)`, tolerating a trailing suffix.

    Compares numerically so `1.6.10` sorts after `1.6.9`, which a string compare
    gets backwards, and that is a real bump this project will reach.
    """

    parts: list[int] = []
    for chunk in version.split("."):
        digits = ""
        for char in chunk:
            if not char.isdigit():
                break
            digits += char
        if not digits:
            break
        parts.append(int(digits))
    if not parts:
        pytest.fail(f"unparseable version string in a pin: {version!r}")
    return tuple(parts)
