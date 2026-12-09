#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Hold the README's table of check names and metadata keys to the code.

Run it from the repository root:

    python scripts/check_readme_metadata.py

The README's section *What a declared-key check carries* (#261) states the
result metadata keys, the check-name format and the artifact schema version,
which a Dagster user meets on every check result. Their home is the code:
`_METADATA_KEYS`, `_PREFIX`, `_SEPARATOR` and `_SUFFIX_LENGTH` in
`src/dagster_dex/checks.py`, and `SCHEMA_VERSION` in
`src/dagster_dex/artifact.py`. The section is a copy, so #249 held it to the
code by a check in the shape of `scripts/check_readme_excerpt.py` (ruling 3.4).
This is that check:

- **every key in `_METADATA_KEYS` has a row, and every row's key is one of
  them,** once: a key row twice pads the table without holding more;
- **the check name, its suffix and the schema version** the second table gives,
  each in exactly one row, are the ones the constants spell;
- **the check-name prefix `docs/design/dagster-to-dex.md` states** in prose is
  `_PREFIX` and `_SEPARATOR` joined (ruling 7.15).

What this does NOT hold: the *Carried on* and *What it holds* cells, and the
third column of the second table, which are read against the code by a person
in the change that touches them; the prose around the tables; and any other
statement of these values in the design documents, which name them by symbol
and which `tests/test_design_docs.py` resolves.

The section is found by its marker comment, and EXACTLY ONE marker must exist.
Every table row between it and the next heading must be read: a row whose
first cell is a code span is a key row, a row whose first cell is a known
label is a value row, and a header row sits directly above its separator. Any
other row is refused, so a misspelled label cannot leave a value unread. A
guard that found nothing to hold would pass, which reads the same as a README
that agrees with the code, so a missing or doubled marker, a block with no key
row, or a design document without the prefix sentence is a refusal rather
than a quiet pass.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

#: The comment that sits under the section's heading. Matched as a line
#: prefix, so the comment can say more after it without moving the anchor.
MARKER = "<!-- held to the code: scripts/check_readme_metadata.py"

#: The labels of the value rows, each read once.
CHECK_NAME = "Check name"
CHECK_NAME_SUFFIX = "Check name suffix"
SCHEMA_VERSION = "Artifact schema version"

#: The sentence in the design document that states the prefix. Matched across
#: a line break, since the document wraps its prose.
_PREFIX_SENTENCE = re.compile(r"The\s+check\s+is\s+named\s+`([^`]+)`\s+followed")

#: A cell that is one code span and nothing else.
_SPAN = re.compile(r"`([^`]+)`")

#: A Markdown heading, which ends the marked block.
_HEADING = re.compile(r"#{1,6}(\s|$)")

#: A table's separator row: pipes, dashes, colons and spaces only.
_SEPARATOR_ROW = re.compile(r"\|[\s:|-]*-[\s:|-]*\|?\s*$")

#: The start of a line that opens or closes a fenced block.
_FENCES = ("```", "~~~")


class CannotCheck(Exception):
    """The README or the design document cannot be read as this check needs."""


@dataclass(frozen=True)
class Code:
    """The values the code holds, which the README and the design document copy."""

    keys: tuple[str, ...]
    prefix: str
    separator: str
    suffix_length: int
    schema_version: int

    @classmethod
    def read(cls) -> Code:
        """The values as the package in this tree defines them."""
        try:
            import dagster_dex  # noqa: F401 - only whether it imports
        except ImportError:
            sys.path.insert(0, str(REPO_ROOT / "src"))
        from dagster_dex import artifact, checks

        return cls(
            keys=tuple(checks._METADATA_KEYS),
            prefix=checks._PREFIX,
            separator=checks._SEPARATOR,
            suffix_length=checks._SUFFIX_LENGTH,
            schema_version=artifact.SCHEMA_VERSION,
        )

    def values(self) -> dict[str, str]:
        """Each value row's label, and the one code span its value cell must be."""
        return {
            CHECK_NAME: f"{self.prefix}{self.separator}<column>{self.separator}<column>",
            CHECK_NAME_SUFFIX: (
                f"{self.separator}<first {self.suffix_length} characters of the claim id>"
            ),
            SCHEMA_VERSION: str(self.schema_version),
        }


def _block(readme: str) -> list[str]:
    """The lines between the one marker and the next heading, fences skipped."""
    lines = readme.splitlines()
    marks = [i for i, line in enumerate(lines) if line.startswith(MARKER)]
    if len(marks) != 1:
        raise CannotCheck(
            "expected exactly one line starting %r in the README, found %d"
            % (MARKER, len(marks))
        )
    block: list[str] = []
    fenced = False
    for line in lines[marks[0] + 1:]:
        if line.lstrip().startswith(_FENCES):
            fenced = not fenced
        elif fenced:
            continue
        elif _HEADING.match(line):
            break
        else:
            block.append(line)
    return block


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def rows(readme: str, labels: set[str]) -> tuple[list[str], dict[str, list[str]], list[str]]:
    """The key rows' keys, the value rows' code spans by label, and unread rows."""
    block = _block(readme)
    keys: list[str] = []
    values: dict[str, list[str]] = {}
    unread: list[str] = []
    for i, line in enumerate(block):
        if not line.lstrip().startswith("|") or _SEPARATOR_ROW.match(line.strip()):
            continue
        cells = _cells(line)
        key = _SPAN.fullmatch(cells[0])
        following = block[i + 1].strip() if i + 1 < len(block) else ""
        if key:
            keys.append(key.group(1))
        elif cells[0] in labels and len(cells) > 1:
            span = _SPAN.fullmatch(cells[1])
            values.setdefault(cells[0], []).append(span.group(1) if span else cells[1])
        elif not _SEPARATOR_ROW.match(following):
            unread.append(line.strip())
    if not keys:
        raise CannotCheck(
            "no key row lies between the marker and the next heading, so the "
            "check would agree with any code"
        )
    return keys, values, unread


def prefix_stated(design: str) -> str:
    """The prefix the design document's one prefix sentence states."""
    found = _PREFIX_SENTENCE.findall(design)
    if len(found) != 1:
        raise CannotCheck(
            "expected exactly one sentence 'The check is named `...` followed' in "
            "the design document, found %d" % len(found)
        )
    return str(found[0])


def problems(readme: str, design: str, code: Code) -> list[str]:
    """Every way the README's tables or the design document differ from ``code``."""
    expected = code.values()
    keys, values, unread = rows(readme, set(expected))
    found: list[str] = ["a row this check cannot read: %s" % row for row in unread]
    found += [
        "%s has more than one row" % key
        for key, count in sorted(Counter(keys).items())
        if count > 1
    ]
    found += ["%s is a metadata key with no row" % key for key in code.keys if key not in keys]
    found += [
        "%s has a row and is not a metadata key" % key
        for key in sorted(set(keys))
        if key not in code.keys
    ]
    for label, value in expected.items():
        given = values.get(label, [])
        if len(given) != 1:
            found.append("%s has %d rows, not one" % (label, len(given)))
        elif given[0] != value:
            found.append("%s reads %r and the code spells %r" % (label, given[0], value))
    prefix = code.prefix + code.separator
    stated = prefix_stated(design)
    if stated != prefix:
        found.append(
            "docs/design/dagster-to-dex.md states the prefix %r and the code "
            "spells %r" % (stated, prefix)
        )
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--readme", type=Path, default=REPO_ROOT / "README.md")
    parser.add_argument(
        "--design", type=Path, default=REPO_ROOT / "docs" / "design" / "dagster-to-dex.md"
    )
    args = parser.parse_args(argv)

    try:
        found = problems(
            args.readme.read_text(encoding="utf-8"),
            args.design.read_text(encoding="utf-8"),
            Code.read(),
        )
    except CannotCheck as exc:
        print("readme-metadata CANNOT CHECK: %s" % exc, file=sys.stderr)
        return 1

    if found:
        print("readme-metadata REFUSED: the tables differ from the code:", file=sys.stderr)
        for problem in found:
            print("  - %s" % problem, file=sys.stderr)
        print(
            "Change the README's table, or the design document's sentence, in the "
            "same change that moves the constant.",
            file=sys.stderr,
        )
        return 1
    print("readme-metadata OK: the tables and the design document's prefix match the code")
    return 0


if __name__ == "__main__":
    sys.exit(main())
