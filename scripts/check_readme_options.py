#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Hold the README's statements of the config options to the code.

Run it from the repository root:

    python scripts/check_readme_options.py

A Dagster user meets this format's options in `README.md` before anywhere
else, and writes them into `.dex/config.yml`. Their home is the code:
`_KNOWN_OPTIONS`, `_SOURCE_OPTIONS` and `_ARTIFACT_INAPPLICABLE` in
`src/dagster_dex/dex.py`, `DagsterProject.format` and `_TABLE_NAME_KEYS` in
`src/dagster_dex/project.py`. The README's statements of them are copies, held
to the code by this check, in the shape of `scripts/check_readme_metadata.py`
(#299, under #249's decision 7):

- **the options table**, found by its marker comment: one row per option in
  `_KNOWN_OPTIONS`, both ways, each saying whether it names the project's
  source (`_SOURCE_OPTIONS`) and whether it is admitted beside `artifact:`,
  which an option is when it is neither a source option nor in
  `_ARTIFACT_INAPPLICABLE`, and which the `artifact:` row answers with `-`;
- **each `yaml` or `yml` example**, and each literal block opening with
  `project:` in the docstring of `project_from_context`, which `help()`
  prints: its `project.format` is `DagsterProject.format`, and each key
  directly under its `project.options` is a known option;
- **each single-backtick span of the form `name:`** names a known option, or
  is listed in `NOT_OPTIONS` with its reason;
- **the table-name keys**: the one sentence naming the keys a model's relation
  is read from names `_TABLE_NAME_KEYS`, in its order.

What this does NOT hold: the *What it gives* cells and the prose around the
table, read by a person in the change that touches an option; an option named
without its colon; and the docstrings in `src/`, which name the constants.

A guard that found nothing to hold would pass, which reads the same as a
README that agrees with the code, so a missing or doubled marker, a table
with no option row, a row it cannot read, no config example in the README
or in the docstring, an example it cannot read, and a missing or doubled
table-name sentence are each a refusal
rather than a quiet pass.
"""

from __future__ import annotations

import argparse
import inspect
import re
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

#: The comment that sits above the options table. Matched as a line prefix.
MARKER = "<!-- held to the code: scripts/check_readme_options.py"

#: The table's header cells, in order.
COLUMNS = ("Option", "Names the project's source", "Admitted beside `artifact:`", "What it gives")

#: What the admitted column holds in the `artifact:` row itself.
ITSELF = "-"

#: Single-backtick `name:` spans in the README that name no option, each with
#: its reason. None today; a span added for another reason is listed here.
NOT_OPTIONS: dict[str, str] = {}

#: An option written as the README writes one in prose: `name:`, alone in a
#: single-backtick span.
_NAME_SPAN = re.compile(r"(?<!`)`([A-Za-z_]\w*):`(?!`)")

#: The sentence naming the table-name keys, matched across line breaks; its
#: keys are the code spans after it, up to the sentence's end.
_KEYS_SENTENCE = re.compile(r"the\s+first\s+of\s+these\s+keys\s+present:\s+(.+?)\.(?:\s|$)", re.S)

_SPAN = re.compile(r"`([^`]+)`")
#: The fence labels a config example may carry. Both are read, so an example
#: labelled `yml` is held rather than skipped.
_YAML_LABELS = ("yaml", "yml")
_FENCE = re.compile(r"^```(\w*)\n(.*?)^```[ \t]*$", re.M | re.S)
_HEADING = re.compile(r"#{1,6}(\s|$)")
_SEPARATOR_ROW = re.compile(r"\|[\s:|-]*-[\s:|-]*\|?\s*$")


class CannotCheck(Exception):
    """The README cannot be read as this check needs."""


@dataclass(frozen=True)
class Code:
    """The values the code holds, which the README copies."""

    known: frozenset[str]
    sources: frozenset[str]
    inapplicable: frozenset[str]
    format: str
    table_keys: tuple[str, ...]
    docstring: str

    @classmethod
    def read(cls) -> Code:
        """The values as the package in this tree defines them."""
        try:
            import dagster_dex  # noqa: F401 - only whether it imports
        except ImportError:
            sys.path.insert(0, str(REPO_ROOT / "src"))
        from dagster_dex import dex, project

        return cls(
            known=frozenset(dex._KNOWN_OPTIONS),
            sources=frozenset(dex._SOURCE_OPTIONS),
            inapplicable=frozenset(dex._ARTIFACT_INAPPLICABLE),
            format=project.DagsterProject.format,
            table_keys=tuple(project._TABLE_NAME_KEYS),
            docstring=dex.project_from_context.__doc__ or "",
        )

    def row(self, option: str) -> tuple[str, str]:
        """The source and admitted cells the code gives ``option``."""
        source = "yes" if option in self.sources else "no"
        if option == "artifact":
            return source, ITSELF
        admitted = option not in self.sources and option not in self.inapplicable
        return source, "yes" if admitted else "no"


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def table(readme: str) -> list[list[str]]:
    """The cells of each row of the table under the one marker."""
    lines = readme.splitlines()
    marks = [i for i, line in enumerate(lines) if line.startswith(MARKER)]
    if len(marks) != 1:
        raise CannotCheck(
            "expected exactly one line starting %r in the README, found %d" % (MARKER, len(marks))
        )
    rows: list[list[str]] = []
    for line in lines[marks[0] + 1:]:
        if _HEADING.match(line):
            break
        if line.lstrip().startswith("|") and not _SEPARATOR_ROW.match(line.strip()):
            rows.append(_cells(line))
    if not rows or tuple(rows[0]) != COLUMNS:
        raise CannotCheck("the marked table's header is not %r" % (COLUMNS,))
    if len(rows) < 2:
        raise CannotCheck("the marked table has no option row, so it would agree with any code")
    return rows[1:]


def table_problems(readme: str, code: Code) -> list[str]:
    """Every way the options table differs from the code."""
    found: list[str] = []
    listed: list[str] = []
    for cells in table(readme):
        name = _NAME_SPAN.fullmatch(cells[0])
        if not name or len(cells) != len(COLUMNS):
            found.append("a row this check cannot read: %s" % " | ".join(cells))
            continue
        option = name.group(1)
        listed.append(option)
        if option in code.known and (cells[1], cells[2]) != code.row(option):
            found.append(
                "%s: the table says %r, and the code gives %r" % (option, (cells[1], cells[2]), code.row(option))
            )
    found += ["%s is an option with no row" % option for option in sorted(code.known - set(listed))]
    found += ["%s has a row and is not an option" % option for option in sorted(set(listed) - code.known)]
    found += ["%s has more than one row" % option for option in sorted({o for o in listed if listed.count(o) > 1})]
    return found


def _examples_problems(where: str, examples: list[str], code: Code) -> list[str]:
    """Every way the config examples in ``where`` differ from the code."""
    if not examples:
        raise CannotCheck("%s holds no config example, so there is nothing to hold" % where)
    found: list[str] = []
    for number, body in enumerate(examples, start=1):
        try:
            data = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            raise CannotCheck("%s: example %d does not parse: %s" % (where, number, exc)) from exc
        config = data.get("project") if isinstance(data, dict) else None
        options = config.get("options") if isinstance(config, dict) else None
        if not isinstance(config, dict) or not isinstance(options, dict):
            raise CannotCheck("%s: example %d is not a `project:` with `format:` and `options:`" % (where, number))
        if config.get("format") != code.format:
            found.append("%s: example %d names the format %r, not %r" % (where, number, config.get("format"), code.format))
        found += [
            "%s: example %d sets %r, which is not an option" % (where, number, key)
            for key in options
            if key not in code.known
        ]
    return found


def example_problems(readme: str, code: Code) -> list[str]:
    """Every way a `yaml` or `yml` example in the README differs from the code."""
    examples = [body for label, body in _FENCE.findall(readme) if label in _YAML_LABELS]
    return _examples_problems("the README", examples, code)


def docstring_examples(docstring: str) -> list[str]:
    """Each literal block of ``docstring`` that opens with `project:`, dedented."""
    lines = inspect.cleandoc(docstring).splitlines()
    blocks: list[str] = []
    for start, line in enumerate(lines):
        if not line.rstrip().endswith("::"):
            continue
        indent = len(line) - len(line.lstrip())
        block: list[str] = []
        for following in lines[start + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            block.append(following)
        text = textwrap.dedent("\n".join(block)).strip("\n")
        if text.startswith("project:"):
            blocks.append(text + "\n")
    return blocks


def span_problems(readme: str, code: Code) -> list[str]:
    """Every `name:` span in the README's prose that names no option."""
    prose = _FENCE.sub("", readme)
    return [
        "`%s:` is written as an option and is not one" % name
        for name in sorted(set(_NAME_SPAN.findall(prose)))
        if name not in code.known and name not in NOT_OPTIONS
    ]


def keys_problems(readme: str, code: Code) -> list[str]:
    """How the sentence naming the table-name keys differs from the code."""
    found = _KEYS_SENTENCE.findall(_FENCE.sub("", readme))
    if len(found) != 1:
        raise CannotCheck(
            "expected exactly one sentence naming 'the first of these keys present:', found %d" % len(found)
        )
    named = tuple(_SPAN.findall(found[0]))
    if named != code.table_keys:
        return ["the README names the table-name keys %r, and the code reads %r" % (named, code.table_keys)]
    return []


def problems(readme: str, code: Code) -> list[str]:
    """Every way the README's statements of the options, and the factory's
    docstring examples, differ from ``code``."""
    return (
        table_problems(readme, code)
        + example_problems(readme, code)
        + _examples_problems("project_from_context's docstring", docstring_examples(code.docstring), code)
        + span_problems(readme, code)
        + keys_problems(readme, code)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--readme", type=Path, default=REPO_ROOT / "README.md")
    args = parser.parse_args(argv)

    try:
        found = problems(args.readme.read_text(encoding="utf-8"), Code.read())
    except CannotCheck as exc:
        print("readme-options CANNOT CHECK: %s" % exc, file=sys.stderr)
        return 1

    if found:
        print("readme-options REFUSED: the README differs from the code:", file=sys.stderr)
        for problem in found:
            print("  - %s" % problem, file=sys.stderr)
        print("Change the README in the same change that moves the constant.", file=sys.stderr)
        return 1
    print("readme-options OK: the options table, the examples and the spans match the code")
    return 0


if __name__ == "__main__":
    sys.exit(main())
