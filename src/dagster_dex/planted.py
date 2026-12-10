# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Formats built wrong on purpose, to watch the contract refuse.

A contract seen only passing is not yet evidence of anything. These ship
beside :mod:`dagster_dex.conformance` so that an implementer outside this
repository can watch it go red in their own environment, on the same install
that runs it against their format, before trusting its green.

Each is one of this package's own formats with one defect a second format is
likely to ship, and each takes that format's constructor. Wire one to the
contract the way you wire your own format::

    from dagster_dex.conformance import FingerprintedProjectContract
    from dagster_dex.planted import SourceBlindProject

    class TestSourceBlind(FingerprintedProjectContract):
        def make_project(self, declarations, semantics, sources):
            return SourceBlindProject((), declaration_sources=declarations,
                                      semantic_sources=semantics,
                                      source_declarations=sources)

Run it, and the tests each class's docstring names fail while every other
assertion passes, as all of them do on the format it wraps. A defect that stops
failing those tests, or one that starts failing others, means the contract
moved underneath you.

**They wrap this package's formats rather than a toy format of their own.** A
shipped name is public surface, and a toy shipped to carry them would be a
second format to keep. :class:`SourceBlindProject`, :class:`RaisingProject`,
:class:`DataTestsBlindProject` and :class:`ArgumentsBlindProject` wrap
:class:`~dagster_dex.project.DagsterProject`, so they are tier 2 and reach
the tier-1 and tier-2 contracts. The rest wrap
:class:`~dagster_dex.project.EditableDagsterProject`, so they are tier 3, and
are wired to ``EditableProjectContract`` through that contract's hook, which
stages a target a human edited after the edit was proposed and so builds the
directory the format writes into.

**:class:`DataTestsBlindProject` and :class:`ArgumentsBlindProject` read only
dbt's older spelling** (#115, #119): the first reads an entry's tests under
``tests:`` alone, and the second a test's inputs beside its name alone. Each
fails the cases ``ProjectSourceContract`` writes in dbt's current spelling for
it, and no other.

**The write-path defects on record are tier-3 formats here** (#200):
:class:`HalfRefusingProject`, :class:`CreateBlindProject` and
:class:`PrefixMatchingProject`. Each is the replacement
``docs/design/verification.md`` records planting in ``project.py``, under the
name it gives the defect, made here as a subclass, and each fails one test of
the tier-3 contract, the one built for it. :class:`ConfirmBlindProject` is
tier 3 as well, and is not one of them.

This module does not import pytest, so it imports wherever the package does.
Like the contract's builders, the class names in ``__all__`` are public
surface.

Measures: src/dagster_dex/protocol.py, ProjectSource
Measures: src/dagster_dex/protocol.py, FingerprintedProject
Measures: src/dagster_dex/protocol.py, EditableProject
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

# `_TEST_KEYS` is read from the parser rather than written again here: the keys
# dbt lists an entry's tests under have one home (#249, ruling 2.10).
from .declarations import _TEST_KEYS
from .model import Fingerprint, ProjectDeclarations, definition_hash
from .project import DagsterProject, EditableDagsterProject, _within
from .protocol import EditOutcome, ProposedEdit

__all__ = [
    "ArgumentsBlindProject",
    "ConfirmBlindProject",
    "CreateBlindProject",
    "DataTestsBlindProject",
    "HalfRefusingProject",
    "PrefixMatchingProject",
    "RaisingProject",
    "SourceBlindProject",
]


class SourceBlindProject(DagsterProject):
    """Fingerprints the models alone, so a new warehouse dependency is no drift.

    Breaks the tier-2 statement in ``FingerprintedProject``: the fingerprint
    is what drift is read from, and this one cannot see the sources a project
    declares. Under ``FingerprintedProjectContract`` it fails exactly
    ``test_gaining_an_external_source_is_visible_as_drift`` and
    ``test_repointing_a_source_to_another_schema_is_drift``.
    """

    def fingerprint(self) -> Fingerprint:
        full = super().fingerprint()
        return Fingerprint(
            layers={k: v for k, v in full.layers.items() if k != "sources"},
            models=full.models,
        )


class RaisingProject(DagsterProject):
    """Parses its declarations with no guard, so bad YAML is an exception.

    Breaks the tier-1 statement in ``ProjectSource``: ``declarations()`` must
    not raise. Under ``ProjectSourceContract``, and so under
    ``FingerprintedProjectContract``, it fails exactly
    ``test_malformed_input_never_raises`` and
    ``test_malformed_input_is_explained_rather_than_silent``, each with the
    parser's ``yaml.YAMLError``. Source declarations keep the guard, so the
    source channel's assertion passes: a format can be careful on one input
    and not on the other.
    """

    def declarations(self) -> ProjectDeclarations:
        for text in self._declaration_sources.values():
            yaml.safe_load(text)
        return super().declarations()


class DataTestsBlindProject(DagsterProject):
    """Reads an entry's tests under ``tests:`` alone, so ``data_tests:`` declares nothing.

    Breaks the tier-1 statement in ``ProjectSource`` for dbt's current
    spelling: ``data_tests:`` is dbt's key for an entry's tests, and ``tests:``
    its older alias. This one parses each declaration file as though
    ``data_tests:`` were absent, which is the shape of a parser that reads
    ``entry.get("tests")`` and nothing else, the defect #115 found here. Under
    ``ProjectSourceContract``, and so under ``FingerprintedProjectContract``,
    it fails exactly ``test_a_key_listed_under_data_tests_is_read``, with an
    ``AssertionError``. Every other case writes ``tests:``, so every other
    assertion passes.
    """

    def declarations(self) -> ProjectDeclarations:
        return _declarations_rewritten(self, _drop_data_tests)


class ArgumentsBlindProject(DagsterProject):
    """Reads a test's inputs beside its name alone, so ``arguments:`` holds none.

    Breaks the tier-1 statement in ``ProjectSource`` for dbt's current
    spelling: dbt asks for a test's inputs under ``arguments:``, and reads the
    older form, the inputs beside the test's name, beneath it. This one parses
    each declaration file as though ``arguments:`` were absent, which is the
    shape of a parser that reads ``payload.get("combination_of_columns")`` and
    nothing else, the defect #119 found here. Under ``ProjectSourceContract``,
    and so under ``FingerprintedProjectContract``, it fails exactly
    ``test_a_composite_key_with_its_columns_under_arguments_is_read`` and
    ``test_a_join_with_its_inputs_under_arguments_is_read``, each with an
    ``AssertionError``. Every other case writes the inputs beside the test's
    name, so every other assertion passes.
    """

    def declarations(self) -> ProjectDeclarations:
        return _declarations_rewritten(self, _drop_arguments)


def _declarations_rewritten(
    project: DagsterProject, rewrite: Callable[[dict[str, Any]], bool]
) -> ProjectDeclarations:
    """``project``'s declarations, parsed from its declaration files with
    ``rewrite`` applied to every model and column entry first.

    Only a file in which ``rewrite`` dropped something is re-written, so every
    other file is parsed from the text the project was built from, and the
    defect reaches nothing but the spelling it is built to miss. A file that
    is not readable YAML is passed through as it is, so the format's own note
    for it still appears. The rewritten text is used for the one parse
    :meth:`DagsterProject.declarations` memoizes, and the text the project
    was built from is put back after it.
    """

    held = project._declaration_sources
    project._declaration_sources = {
        origin: _rewritten(text, rewrite) for origin, text in held.items()
    }
    try:
        return DagsterProject.declarations(project)
    finally:
        project._declaration_sources = held


def _rewritten(text: str, rewrite: Callable[[dict[str, Any]], bool]) -> str:
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError:
        return text
    if not isinstance(document, dict):
        return text
    entries: list[dict[str, Any]] = []
    for model in document.get("models") or []:
        if isinstance(model, dict):
            entries.append(model)
            entries.extend(c for c in model.get("columns") or [] if isinstance(c, dict))
    dropped = [rewrite(entry) for entry in entries]
    return str(yaml.safe_dump(document, sort_keys=False)) if any(dropped) else text


def _drop_data_tests(entry: dict[str, Any]) -> bool:
    if "data_tests" not in entry:
        return False
    # The planted defect: the entry's `data_tests:` is never read.
    del entry["data_tests"]
    return True


def _drop_arguments(entry: dict[str, Any]) -> bool:
    tests: list[dict[str, Any]] = []
    for key in _TEST_KEYS:
        listed = entry.get(key)
        tests.extend(t for t in (listed if isinstance(listed, list) else []) if isinstance(t, dict))
    # A test's inputs sit in its mapping when it is named by `test_name:`, and
    # one level down when it is named by its one key.
    holders = tests + [p for t in tests for p in t.values() if isinstance(p, dict)]
    holding = [h for h in holders if "arguments" in h]
    for holder in holding:
        # The planted defect: a test's `arguments:` is never read.
        del holder["arguments"]
    return bool(holding)


class ConfirmBlindProject(EditableDagsterProject):
    """Writes every edit as though confirmed, so a human's edit is overwritten.

    Breaks the tier-3 statement in ``EditableProject``: a target that moved
    after the edit was proposed is a conflict, and a write left unconfirmed
    refuses the whole set. This one still checks every pin and still reports
    the conflict, then writes anyway, which is the shape of a format whose
    ``confirmed`` flag is dropped on the way down to the writer. Under
    ``EditableProjectContract`` it fails exactly
    ``test_an_unconfirmed_write_refuses_a_target_that_moved``,
    ``test_the_outcome_reports_what_happened``,
    ``test_one_conflict_refuses_the_clean_edit_beside_it`` and
    ``test_a_create_whose_target_now_exists_is_a_conflict``, each with an
    ``AssertionError``. The second is the same defect read from the outcome:
    the overwritten target is reported in ``written``, so a caller marks the
    proposal applied. The last two stage a conflict of their own, a mixed set
    and a create over a file that exists, and an override nobody gave writes
    through both. A confirmed write still lands, so the override assertion
    passes, and containment is untouched, so the surface assertions pass.

    That it still reports the conflict is how it is built, not something the
    contract holds: the outcome assertion fails on ``written`` before it reads
    ``conflicts``, and the last two fail on the overwritten target before they
    read either, so a variant that also dropped the conflict would fail the
    same four tests.
    """

    def propose_edits(
        self,
        edits: Sequence[ProposedEdit],
        *,
        root: str | os.PathLike[str] | None = None,
        confirmed: bool = False,
    ) -> EditOutcome:
        del confirmed  # the planted defect: the caller's answer is never read
        return super().propose_edits(edits, root=root, confirmed=True)


class HalfRefusingProject(EditableDagsterProject):
    """Lets the edits that did not conflict land, so a refused set is half written.

    Breaks the tier-3 statement in ``EditableProject``: with ``confirmed``
    false, a single conflict refuses *every* edit in the set. This one checks
    every pin and reports the conflicts, then writes the edits that did not
    conflict, which is the shape of a writer that refuses per edit rather than
    per set. Under
    ``EditableProjectContract`` it fails exactly
    ``test_one_conflict_refuses_the_clean_edit_beside_it``, with an
    ``AssertionError``: the clean edit is reported in ``written``. A set of one
    conflicting edit has no clean half, so every other assertion passes.
    """

    def propose_edits(
        self,
        edits: Sequence[ProposedEdit],
        *,
        root: str | os.PathLike[str] | None = None,
        confirmed: bool = False,
    ) -> EditOutcome:
        refused = super().propose_edits(edits, root=root, confirmed=confirmed)
        if not refused.conflicts or confirmed:
            return refused
        moved = {conflict.key for conflict in refused.conflicts}
        clean = [edit for edit in edits if edit.key not in moved]
        # The planted defect: the clean half is written anyway.
        landed = super().propose_edits(clean, root=root) if clean else EditOutcome()
        return EditOutcome(written=landed.written, conflicts=refused.conflicts)


class CreateBlindProject(EditableDagsterProject):
    """Reads a create's absent pin as no expectation, so a new file is overwritten.

    Breaks the tier-3 statement in ``EditableProject``: ``pinned_hash=None``
    says the target did not exist when the edit was proposed, and a file there
    now is a conflict. This one re-pins every create to whatever its target
    holds before checking, which is the shape of a writer whose check reads
    ``None`` as "nothing to compare". Under ``EditableProjectContract`` it fails
    exactly ``test_a_create_whose_target_now_exists_is_a_conflict``, with an
    ``AssertionError``. The staged edit is pinned to a real hash, so every
    other assertion passes.
    """

    def propose_edits(
        self,
        edits: Sequence[ProposedEdit],
        *,
        root: str | os.PathLike[str] | None = None,
        confirmed: bool = False,
    ) -> EditOutcome:
        base = Path(root) if root is not None else self._root
        return super().propose_edits(
            [self._repinned(base, edit) for edit in edits], root=root, confirmed=confirmed
        )

    def _repinned(self, base: Path, edit: ProposedEdit) -> ProposedEdit:
        if edit.pinned_hash is not None or not _within(edit.key, self._surface):
            return edit
        target = base / PurePosixPath(edit.key)
        if not target.is_file():
            return edit
        # The planted defect: absence is not checked, so it is never wrong.
        return replace(edit, pinned_hash=definition_hash(target.read_text(encoding="utf-8")))


class PrefixMatchingProject(EditableDagsterProject):
    """Admits a key by string prefix, so a sibling of the surface is written.

    Breaks the containment the write tier holds to: ``declarations`` admits
    ``declarations/orders.yml`` and not ``declarations_backup/orders.yml``.
    This one admits every key that starts with a declared prefix's
    characters, which is the shape of a containment check written as
    ``startswith``. An escape through ``..`` or an absolute key is still
    refused, as it is before any surface is consulted. Under
    ``EditableProjectContract`` it fails exactly
    ``test_a_key_that_only_shares_a_prefix_with_the_surface_is_refused``, with
    an ``AssertionError``. The surface it declares is unchanged and every key
    the contract stages is inside it, so every other assertion passes.
    """

    def propose_edits(
        self,
        edits: Sequence[ProposedEdit],
        *,
        root: str | os.PathLike[str] | None = None,
        confirmed: bool = False,
    ) -> EditOutcome:
        declared = self._surface
        # The planted defect: a key that only starts with a prefix is admitted.
        keys = [edit.key.replace("\\", "/") for edit in edits]
        self._surface = declared + tuple(
            key for key in keys if any(key.startswith(p) for p in declared)
        )
        try:
            return super().propose_edits(edits, root=root, confirmed=confirmed)
        finally:
            self._surface = declared

# What `__all__` holds by construction, checked when the module loads: every
# name it exports is defined here. An explicit `raise`, never `assert`, which
# `python -O` strips; its plant is in `tests/test_load_time_checks.py`.
if [name for name in __all__ if name not in globals()]:
    raise RuntimeError("planted: a name in __all__ is not defined in the module")
