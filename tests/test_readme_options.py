# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The check that holds the README's statements of the options to the code (#299).

`scripts/check_readme_options.py` reads `README.md` and the package's own
constants, and no run's output, so it runs here, in the engine-free control,
on every interpreter the control runs on and inside the `tests` gate. This
file:

- runs the check on the README and the code as they stand, which is the check
  itself, and its quiet case;
- shows it refuse each way the README can fall out of step with a constant,
  one case per clause its docstring states, each planted in the code it
  compares against or in a copy of the README: an option with no row, a row
  for no option, a row written twice, a source or an admitted cell the code
  does not give, an example's format or option in the README and in the
  factory's docstring, a `name:` span, and the table-name keys;
- shows it refuse a README it cannot read, rather than pass having checked
  nothing: a missing or doubled marker, a table whose header or rows it cannot
  read, no config example in the README or in the docstring, an example it
  cannot read, and a missing or doubled table-name sentence.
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


guard = _load("check_readme_options")

README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
CODE = guard.Code.read()


def _line(start: str) -> str:
    (line,) = [line for line in README.splitlines() if line.startswith(start)]
    return line


_MARKER = _line(guard.MARKER)
_NAME_ROW = _line("| `name:` |")


def test_the_readme_matches_the_code(capsys: pytest.CaptureFixture[str]):
    assert guard.main([]) == 0, capsys.readouterr().err
    assert "readme-options OK" in capsys.readouterr().out


@pytest.mark.parametrize(
    "code, readme, problem",
    [
        (dataclasses.replace(CODE, known=CODE.known | {"planted"}), README, "planted is an option with no row"),
        (dataclasses.replace(CODE, known=CODE.known - {"name"}), README, "name has a row and is not an option"),
        (CODE, README.replace(_NAME_ROW, _NAME_ROW + "\n" + _NAME_ROW), "name has more than one row"),
        (dataclasses.replace(CODE, sources=frozenset({"assets"})), README, "artifact: the table says"),
        (dataclasses.replace(CODE, inapplicable=CODE.inapplicable | {"relations"}), README, "relations: the table says"),
        (dataclasses.replace(CODE, format="dagster_planted"), README, "names the format 'dagster'"),
        (
            CODE,
            README.replace("    relations:\n      fact_orders", "    relation:\n      fact_orders"),
            "sets 'relation', which is not an option",
        ),
        (CODE, README + "\nSet `relation:` per model.\n", "`relation:` is written as an option"),
        (
            dataclasses.replace(CODE, table_keys=CODE.table_keys[::-1]),
            README,
            "the README names the table-name keys",
        ),
        (CODE, README.replace(_NAME_ROW, "| name | no | no | the project's name |"), "a row this check cannot read"),
        (
            dataclasses.replace(CODE, docstring=CODE.docstring.replace("    relations:\n", "    relation:\n")),
            README,
            "project_from_context's docstring: example 3 sets 'relation', which is not an option",
        ),
        (
            dataclasses.replace(CODE, docstring=CODE.docstring.replace("format: dagster", "format: dagster_planted", 1)),
            README,
            "project_from_context's docstring: example 1 names the format",
        ),
    ],
    ids=[
        "an option with no row",
        "a row for no option",
        "a row written twice",
        "a source cell",
        "an admitted cell",
        "an example's format",
        "an example's option",
        "a name span",
        "the table-name keys",
        "an unread row",
        "a docstring example's option",
        "a docstring example's format",
    ],
)
def test_a_readme_out_of_step_with_the_code_is_refused(code, readme: str, problem: str):
    found = guard.problems(readme, code)
    assert any(problem in line for line in found), found


_HEADER = _line("| Option |")


@pytest.mark.parametrize(
    "readme, cause",
    [
        (README.replace(_MARKER + "\n", ""), "found 0"),
        (README.replace(_MARKER, _MARKER + "\n\n" + _MARKER), "found 2"),
        (README.replace(_HEADER, _HEADER.replace("What it gives", "What it does")), "header is not"),
        (
            "\n".join(line for line in README.splitlines() if not line.startswith("| `")),
            "has no option row",
        ),
        (README.replace("```yaml", "```text"), "the README holds no config example"),
        (README.replace("project:\n  format: dagster", "project: [\n  format: dagster", 1), "does not parse"),
        (README.replace("project:\n  format: dagster", "projects:\n  format: dagster", 1), "is not a `project:`"),
        (README.replace("the first of these keys present", "the first key present"), "found 0"),
        (README + "\nRead from the first of these keys present: `a`, then `b`.\n", "found 2"),
    ],
    ids=[
        "no marker",
        "two markers",
        "a header it cannot read",
        "no option row",
        "no example in the README",
        "an example that does not parse",
        "an example of another shape",
        "no table-name sentence",
        "two table-name sentences",
    ],
)
def test_a_readme_the_check_cannot_read_is_refused(readme: str, cause: str):
    with pytest.raises(guard.CannotCheck, match=cause):
        guard.problems(readme, CODE)


def test_a_docstring_with_no_example_is_refused():
    code = dataclasses.replace(CODE, docstring=CODE.docstring.replace("::", ":"))
    with pytest.raises(guard.CannotCheck, match="project_from_context's docstring holds no config example"):
        guard.problems(README, code)
