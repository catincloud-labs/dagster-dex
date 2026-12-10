# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""DagsterProject against the shipped contract, and the contract going red.

The whole of the wiring is `make_project`. That is the point of shipping the
suite: a second format writes these same few lines and inherits every
assertion, rather than hand-rolling parity tests that drift from the contract
they are supposed to be checking.

**The calibrations at the end run the planted defects the package ships.** A
contract observed only to pass has not been shown to be one, so each format in
`dagster_dex.planted` runs through every test of its tier's contract, tier 2 or
tier 3, and the set that fails has to be exactly the set it is built to fail.
The same holds from the
built wheel, outside this tree, in `scripts/run_the_shipped_contract_from_the_wheel.py`.
Each planted format's docstring names that set as well, and is held to it
(#299).
"""

from __future__ import annotations

import importlib.util
import inspect
import re
import tempfile
from pathlib import Path

import pytest
import yaml

import dagster_dex.planted
from dagster_dex import DagsterProject, ProjectModel, conformance
from dagster_dex.conformance import (
    EditableProjectContract,
    FingerprintedProjectContract,
    a_single_key_declaration,
)
from dagster_dex.model import definition_hash
from dagster_dex.planted import (
    ArgumentsBlindProject,
    ConfirmBlindProject,
    CreateBlindProject,
    DataTestsBlindProject,
    HalfRefusingProject,
    PrefixMatchingProject,
    RaisingProject,
    SourceBlindProject,
)
from dagster_dex.project import EditableDagsterProject
from dagster_dex.protocol import ProposedEdit

MODELS = (
    ProjectModel(name="dim_date", layer="silver"),
    ProjectModel(name="dim_product", layer="silver"),
    ProjectModel(name="fact_orders", depends_on=("dim_date",), layer="gold"),
    ProjectModel(name="fact_sessions", depends_on=("dim_date",), layer="gold"),
    ProjectModel(name="mart_revenue", depends_on=("fact_orders",), layer="platinum"),
)


class TestDagsterProjectConformance(FingerprintedProjectContract):
    def make_project(self, declarations, semantics, sources):
        return DagsterProject(
            MODELS,
            name="demo_project",
            declaration_sources=declarations,
            semantic_sources=semantics,
            source_declarations=sources,
        )


class TestEditableDagsterProjectConformance(EditableProjectContract):
    """The write tier, against the contract this package asks others to pass.

    Held to our own suite as well as to dex-core's, and the two are not
    redundant: theirs judges the translation at the boundary, ours judges the
    mechanism. A format implementing only :mod:`dagster_dex.protocol` - the
    thing this package is actually proposing - is judged by this one alone.
    """

    def an_edit_against_a_changed_target(self):
        return _staged(EditableDagsterProject)


def _staged(project_class):
    """A staged conflict through ``project_class``, as the tier-3 hook returns it."""

    # A fresh directory per call, because both write assertions use this and
    # one of them writes. A shared one would let the second assertion see
    # what the first left behind, which is the failure that makes a staged
    # conflict stop being staged.
    root = Path(tempfile.mkdtemp())
    directory = root / "declarations"
    directory.mkdir()
    target = directory / "dim_date.yml"
    target.write_text(a_single_key_declaration(), encoding="utf-8", newline="\n")

    project = project_class(
        MODELS,
        root=root,
        surface=("declarations",),
        declaration_sources={
            "declarations/dim_date.yml": target.read_text(encoding="utf-8")
        },
    )
    edits = [
        ProposedEdit(
            key="declarations/dim_date.yml",
            new_content="models: []\n",
            pinned_hash=definition_hash(target.read_text(encoding="utf-8")),
        )
    ]

    # The human, arriving during review. Everything above is the proposal;
    # this line is what the write tier exists to notice.
    target.write_text(
        "models: [{name: edited_by_a_human}]\n", encoding="utf-8", newline="\n"
    )

    return project, edits, lambda: target.read_text(encoding="utf-8")


# --- calibration: the shipped planted defects, and the contract going red -----

def _tests_of(contract):
    """Every test a contract defines, read off it rather than listed, so a test
    the contract gains is run against each defect too."""

    return tuple(sorted(name for name in dir(contract) if name.startswith("test_")))


#: The tier-2 contract's tests, and the tier-3 contract's.
CONTRACT_TESTS = _tests_of(FingerprintedProjectContract)
WRITE_CONTRACT_TESTS = _tests_of(EditableProjectContract)

#: What each planted defect is built to fail, and how: `PLANTED` for tier 2,
#: `PLANTED_WRITE` for tier 3. Every other test of its tier's contract has to
#: pass on it. `REFUSING` in `scripts/run_the_shipped_contract_from_the_wheel.py`
#: holds the same sets, both tiers, against the built wheel. The tests at the
#: end of this file hold both tables to `dagster_dex.planted.__all__`,
#: `REFUSING` to both tables, and each class's docstring to its entry.
PLANTED = {
    SourceBlindProject: {
        "test_gaining_an_external_source_is_visible_as_drift": AssertionError,
        "test_repointing_a_source_to_another_schema_is_drift": AssertionError,
    },
    RaisingProject: {
        "test_malformed_input_never_raises": yaml.YAMLError,
        "test_malformed_input_is_explained_rather_than_silent": yaml.YAMLError,
    },
    # dbt's older spelling read alone (#115, #119), one spelling each.
    DataTestsBlindProject: {
        "test_a_key_listed_under_data_tests_is_read": AssertionError,
    },
    ArgumentsBlindProject: {
        "test_a_composite_key_with_its_columns_under_arguments_is_read": AssertionError,
        "test_a_join_with_its_inputs_under_arguments_is_read": AssertionError,
    },
}
PLANTED_WRITE = {
    ConfirmBlindProject: {
        "test_an_unconfirmed_write_refuses_a_target_that_moved": AssertionError,
        "test_the_outcome_reports_what_happened": AssertionError,
        "test_one_conflict_refuses_the_clean_edit_beside_it": AssertionError,
        "test_a_create_whose_target_now_exists_is_a_conflict": AssertionError,
    },
    # The three write-path defects on record (#200), one test each.
    HalfRefusingProject: {"test_one_conflict_refuses_the_clean_edit_beside_it": AssertionError},
    CreateBlindProject: {"test_a_create_whose_target_now_exists_is_a_conflict": AssertionError},
    PrefixMatchingProject: {
        "test_a_key_that_only_shares_a_prefix_with_the_surface_is_refused": AssertionError,
    },
}


def _wired(project_class):
    class Wired(FingerprintedProjectContract):
        def make_project(self, declarations, semantics, sources):
            return project_class(
                MODELS,
                name="demo_project",
                declaration_sources=declarations,
                semantic_sources=semantics,
                source_declarations=sources,
            )

    return Wired


def _wired_to_write(project_class):
    class Wired(EditableProjectContract):
        def an_edit_against_a_changed_target(self):
            return _staged(project_class)

    return Wired


def _failures(contract_class, tests=CONTRACT_TESTS):
    """Run every contract test; return ``{name: exception type}`` for each failure.

    Only the two kinds a defect here raises are caught. Anything else
    propagates and fails the calibration, rather than counting as a refusal.
    """

    failed = {}
    for name in tests:
        try:
            getattr(contract_class(), name)()
        except (AssertionError, yaml.YAMLError) as error:
            failed[name] = type(error)
    return failed


@pytest.mark.parametrize(
    ("planted", "tests"),
    [(PLANTED, CONTRACT_TESTS), (PLANTED_WRITE, WRITE_CONTRACT_TESTS)],
    ids=["tier-2", "tier-3"],
)
def test_the_calibration_reads_a_contract_that_is_not_empty(planted, tests):
    """The positive control: an empty list of tests would fail nothing."""

    assert planted
    for expected in planted.values():
        assert set(expected) <= set(tests)
    # A union, not a sum: two formats failing one test is one test failed.
    assert len(tests) > len(set().union(*planted.values()))


@pytest.mark.parametrize("planted", list(PLANTED), ids=lambda cls: cls.__name__)
def test_each_planted_defect_fails_exactly_the_tests_it_is_built_to_fail(planted):
    # The clean arm first: every assertion passes on the honest format.
    assert _failures(_wired(DagsterProject)) == {}

    failures = _failures(_wired(planted))

    assert set(failures) == set(PLANTED[planted])
    for name, kind in PLANTED[planted].items():
        assert issubclass(failures[name], kind), (name, failures[name])


@pytest.mark.parametrize("planted", list(PLANTED_WRITE), ids=lambda cls: cls.__name__)
def test_each_planted_write_defect_fails_exactly_the_tests_it_is_built_to_fail(planted):
    # The clean arm first: every write assertion passes on the honest format.
    assert _failures(_wired_to_write(EditableDagsterProject), WRITE_CONTRACT_TESTS) == {}

    failures = _failures(_wired_to_write(planted), WRITE_CONTRACT_TESTS)

    assert set(failures) == set(PLANTED_WRITE[planted])
    for name, kind in PLANTED_WRITE[planted].items():
        assert issubclass(failures[name], kind), (name, failures[name])


# --- the lists that name the planted formats, compared with what ships --------
#
# #263, under #249's rulings 5.2 and 7.1. The formats `dagster_dex.planted`
# ships are named by hand in `PLANTED` and `PLANTED_WRITE` above, in the wheel
# run's lists, and in the table under *Watching it refuse*. Each is held to
# `dagster_dex.planted.__all__` here, both ways, so a format added to the
# module and to no list, or a list entry the module no longer ships, is red in
# the step that runs without the engine.

REPO = Path(__file__).resolve().parent.parent
WHEEL_RUN = REPO / "scripts" / "run_the_shipped_contract_from_the_wheel.py"
OUTSIDE_THE_TREE = REPO / "scripts" / "a_format_outside_the_tree.py"
GUIDE = REPO / "docs" / "design" / "implementing-a-format.md"


def _shipped():
    names = set(dagster_dex.planted.__all__)
    # The floor: an empty `__all__` would agree with every empty list.
    assert names, "dagster_dex.planted.__all__ names no format"
    return names


def _loaded(path):
    """A script loaded by path, since `scripts/` is not a package."""

    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wheel_run():
    return _loaded(WHEEL_RUN)


def _collected_classes():
    """The `Test*` classes pytest collects from the module the wheel run copies.

    Read off the loaded module's namespace rather than its `class` statements,
    since pytest collects a class bound there by assignment or import as well.
    """

    module = _loaded(OUTSIDE_THE_TREE)
    return {
        name for name, value in vars(module).items()
        if name.startswith("Test") and inspect.isclass(value)
    }


def _reported(kind):
    """How a JUnit failure message names an exception of ``kind``."""

    if kind.__module__ == "builtins":
        return kind.__name__
    return f"{kind.__module__}.{kind.__qualname__}"


def test_the_planted_tables_name_every_format_planted_ships():
    named = {cls.__name__ for cls in (*PLANTED, *PLANTED_WRITE)}

    assert named == _shipped()


def test_the_wheel_runs_lists_name_every_format_and_every_class_it_collects():
    wheel = _wheel_run()
    listed = set(wheel.TIER_TWO) | set(wheel.TIER_THREE)

    assert listed == _collected_classes()
    assert set(wheel.PASSING) <= listed
    refusing = {name.removeprefix("Test") for name in listed - set(wheel.PASSING)}
    assert refusing == _shipped()


def test_refusing_holds_what_the_planted_tables_hold():
    """`REFUSING` is a copy kept on purpose, since the wheel run reads none of
    the tree's test files. Held equal here, each kind of error by the prefix
    a JUnit failure message reports it under.

    The prefix check is necessary, not sufficient: what raises can be a
    subclass from another module (`yaml.parser.ParserError` for
    `yaml.YAMLError`), so a prefix can begin the listed kind's name and still
    miss the raised one. The wheel run, which reads the raised message, is the
    authority on the prefix."""

    refusing = _wheel_run().REFUSING
    planted = {f"Test{cls.__name__}": tests for cls, tests in {**PLANTED, **PLANTED_WRITE}.items()}

    assert {cls: set(tests) for cls, tests in refusing.items()} == {
        cls: set(tests) for cls, tests in planted.items()
    }
    for cls, tests in planted.items():
        for test, kind in tests.items():
            prefix = refusing[cls][test]
            assert prefix and _reported(kind).startswith(prefix), (cls, test, prefix, kind)


def test_the_watching_it_refuse_table_names_every_format_planted_ships():
    text = GUIDE.read_text(encoding="utf-8")
    section = text.partition("\n### Watching it refuse\n")[2].splitlines()
    # The table is the first run of `|` lines; it ends at the first line that
    # is not one. The header and its separator are the run's first two lines.
    start = next((i for i, line in enumerate(section) if line.startswith("|")), len(section))
    table = []
    for line in section[start:]:
        if not line.startswith("|"):
            break
        table.append(line)
    rows = table[2:]
    named = {
        row.split("|")[1].strip().strip("`").removeprefix("dagster_dex.planted.")
        for row in rows
    }

    assert named == _shipped()


#: A double-backticked span in a docstring, where a planted format's docstring
#: names the contract, the tests and the exception.
_SPAN = re.compile(r"``([^`]+)``")


@pytest.mark.parametrize(
    ("planted", "contract"),
    [(cls, FingerprintedProjectContract) for cls in PLANTED]
    + [(cls, EditableProjectContract) for cls in PLANTED_WRITE],
    ids=lambda value: value.__name__,
)
def test_each_planted_docstring_names_what_its_table_entry_holds(planted, contract):
    """The module docstring of `dagster_dex.planted` tells an implementer that
    the tests each class's docstring names are the ones that fail, so those
    names are a copy of the class's entry in `PLANTED` or `PLANTED_WRITE`, held
    equal here (#299). So are the contract and the exception, where the
    docstring names them: a contract named is the one the entry runs under or
    a base of it, and the exceptions named are the entry's."""

    tests = {**PLANTED, **PLANTED_WRITE}[planted]
    spans = _SPAN.findall(inspect.getdoc(planted) or "")
    assert {span for span in spans if span.startswith("test_")} == set(tests)
    contracts = [span for span in spans if span.endswith("Contract")]
    wrong = [name for name in contracts if not issubclass(contract, getattr(conformance, name))]
    assert not wrong, f"{planted.__name__} names contracts it does not run under: {wrong}"
    errors = {span.rsplit(".", 1)[-1] for span in spans if span.endswith("Error")}
    assert not errors or errors == {kind.__name__ for kind in tests.values()}, errors
