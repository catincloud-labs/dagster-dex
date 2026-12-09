# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The check that holds the README's table of keys and names to the code (#261).

`scripts/check_readme_metadata.py` reads two tracked files and the package's
own constants, and no run's output, so it runs here, in the engine-free
control, on every interpreter the control runs on and inside the `tests` gate.
This file:

- runs the check on the README, the design document and the code as they
  stand, which is the check itself, and its quiet case;
- shows it refuse each way #261 names for the README or the design document
  to fall out of step with a constant: a key the code adds with no row, a row
  the code has no key for, a changed separator or schema version, and a
  changed prefix the design document does not follow, each planted in the
  code the check compares against. A changed prefix or suffix length reaches
  the table through the branch the separator's case already fires, so it has
  no case of its own here (#261's pull request records both);
- shows it refuse a README or a design document it cannot read, rather than
  pass having checked nothing, and a table with a row it cannot read, a key
  row twice, or a value row missing.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


guard = _load("check_readme_metadata")

README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
DESIGN = (REPO_ROOT / "docs" / "design" / "dagster-to-dex.md").read_text(encoding="utf-8")
CODE = guard.Code.read()


def _marker_line() -> str:
    (line,) = [line for line in README.splitlines() if line.startswith(guard.MARKER)]
    return line


def test_the_readme_and_the_design_document_match_the_code(capsys: pytest.CaptureFixture[str]):
    assert guard.main([]) == 0, capsys.readouterr().err
    assert "readme-metadata OK" in capsys.readouterr().out


@pytest.mark.parametrize(
    "code, problem",
    [
        (
            dataclasses.replace(CODE, keys=(*CODE.keys, "dagster_dex/planted")),
            "dagster_dex/planted is a metadata key with no row",
        ),
        (
            dataclasses.replace(CODE, keys=CODE.keys[1:]),
            "%s has a row and is not a metadata key" % CODE.keys[0],
        ),
        (dataclasses.replace(CODE, separator="___"), "Check name reads"),
        (dataclasses.replace(CODE, schema_version=2), "Artifact schema version reads"),
        (dataclasses.replace(CODE, prefix="declared_grain"), "dagster-to-dex.md states the prefix"),
    ],
    ids=[
        "key with no row",
        "row with no key",
        "separator",
        "schema version",
        "prefix in the design document",
    ],
)
def test_a_constant_the_tables_do_not_follow_is_refused(code, problem: str):
    found = guard.problems(README, DESIGN, code)
    assert any(problem in line for line in found), found


@pytest.mark.parametrize(
    "readme, design, cause",
    [
        (README.replace(_marker_line() + "\n", ""), DESIGN, "found 0"),
        (README.replace(_marker_line(), _marker_line() + "\n\n" + _marker_line()), DESIGN, "found 2"),
        (README.replace("| `dagster_dex/", "| dagster_dex/"), DESIGN, "no key row"),
        (README, DESIGN.replace("The check is named", "The check is called"), "found 0"),
    ],
    ids=["no marker", "two markers", "no key row", "no prefix sentence"],
)
def test_a_document_the_check_cannot_read_is_refused(readme: str, design: str, cause: str):
    with pytest.raises(guard.CannotCheck, match=cause):
        guard.problems(readme, design, CODE)


def _row(start: str) -> str:
    (line,) = [line for line in README.splitlines() if line.startswith(start)]
    return line


_MODEL_ROW = _row("| `dagster_dex/model`")


@pytest.mark.parametrize(
    "readme, problem",
    [
        (
            README.replace("| Check name suffix |", "| Check-name suffix |"),
            "a row this check cannot read: | Check-name suffix",
        ),
        (
            README.replace(_MODEL_ROW, _MODEL_ROW + "\n" + _MODEL_ROW),
            "dagster_dex/model has more than one row",
        ),
        (
            README.replace(_row("| Artifact schema version |") + "\n", ""),
            "Artifact schema version has 0 rows, not one",
        ),
    ],
    ids=["unread row", "doubled key row", "missing value row"],
)
def test_a_table_the_check_cannot_hold_is_refused(readme: str, problem: str):
    found = guard.problems(readme, DESIGN, CODE)
    assert any(line.startswith(problem) for line in found), found
