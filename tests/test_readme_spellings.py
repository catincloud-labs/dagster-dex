# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The check that holds the README's marked dbt spellings to the kept list (#267).

`scripts/check_readme_spellings.py` reads two tracked files and no run's
output, so, unlike the excerpt check beside it, it runs here, in the
engine-free control, on every interpreter the control runs on and inside the
`tests` gate. This file:

- runs the check on the README and the registry as they stand, which is the
  check itself, and its quiet case;
- shows it refuse a marked spelling the kept list does not carry, by dropping
  one from a copy of the list;
- shows it refuse a README with no marker, with two, or with a marker and no
  marked spelling below it, each planted in a copy of the README, rather than
  pass having checked nothing.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


guard = _load("check_readme_spellings")
loader = _load("load_registry")

README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
REGISTRY = loader.REGISTRIES / "dbt-spelling.yml"


def _marker_line() -> str:
    (line,) = [line for line in README.splitlines() if line.startswith(guard.MARKER)]
    return line


def test_each_spelling_the_readme_marks_is_on_the_kept_list(capsys: pytest.CaptureFixture[str]):
    assert guard.main([]) == 0, capsys.readouterr().err
    assert "readme-spellings OK" in capsys.readouterr().out


def test_a_marked_spelling_dropped_from_the_kept_list_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    registry = loader.load(REGISTRY)
    registry["kept"] = [entry for entry in registry["kept"] if entry["spelling"] != "field"]
    planted = tmp_path / "dbt-spelling.yml"
    planted.write_text(yaml.safe_dump(registry, sort_keys=False), encoding="utf-8")

    assert guard.main(["--registry", str(planted)]) == 1
    err = capsys.readouterr().err
    assert "REFUSED" in err and "  - field\n" in err


@pytest.mark.parametrize(
    "readme, cause",
    [
        (README.replace(_marker_line() + "\n", ""), "found 0"),
        (README.replace(_marker_line(), _marker_line() + "\n\n" + _marker_line()), "found 2"),
        (README.replace("``", "`"), "no spelling is marked"),
    ],
    ids=["no marker", "two markers", "no marked spelling"],
)
def test_a_readme_the_check_cannot_read_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], readme: str, cause: str
):
    planted = tmp_path / "README.md"
    planted.write_text(readme, encoding="utf-8")

    assert guard.main(["--readme", str(planted)]) == 1
    err = capsys.readouterr().err
    assert "CANNOT CHECK" in err and cause in err


# --- Edge cases, run on the branch and removed before the merge -------------


def test_edge_a_mark_after_the_next_heading_is_not_held(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    planted = tmp_path / "README.md"
    planted.write_text(
        README.replace("## What this is\n", "## What this is\n\n``not_a_kept_spelling``\n"),
        encoding="utf-8",
    )
    assert guard.main(["--readme", str(planted)]) == 0, capsys.readouterr().err


def test_edge_only_a_span_in_exactly_two_backticks_is_a_mark():
    readme = guard.MARKER + " -->\n\n`one` ```two``` ``three`` `` four ``\n\n## next\n\n``five``\n"
    assert guard.marked(readme) == ["three", "four"]


def test_edge_a_comment_in_a_fence_does_not_end_the_block_and_a_fence_holds_no_mark(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    fence = "```yaml\n# a comment\nkey: ``inside_the_fence``\n```\n\nAnd ``after_the_fence``.\n\n"
    planted = tmp_path / "README.md"
    planted.write_text(
        README.replace(_marker_line() + "\n\n", _marker_line() + "\n\n" + fence), encoding="utf-8"
    )
    assert guard.main(["--readme", str(planted)]) == 1
    err = capsys.readouterr().err
    assert "  - after_the_fence\n" in err and "inside_the_fence" not in err
