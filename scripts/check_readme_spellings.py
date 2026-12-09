#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Hold the dbt spellings the README marks to the kept list of spellings read.

Run it from the repository root:

    python scripts/check_readme_spellings.py

The README's section *Which of dbt's spellings the declaration files are read
in* (#254) names the dbt spellings this package reads, and
`registries/dbt-spelling.yml` keeps the same facts as its `kept` list (#255).
The section is a copy of part of that list, so #249 held it to the list by a
check in the shape of `scripts/check_readme_excerpt.py` (ruling 7.7), in one
direction (ruling 7.14): **each spelling the section marks is on the kept
list**, and the section's link to the file reaches the rest. This is that
check (#267).

A spelling is marked by writing it in double backticks, which renders exactly
as a single-backtick code span does, so the marks change nothing a reader of
the rendered README sees. A single-backtick span is not held: the section
names things that are not spellings read, such as `ref()`, this package's own
options, and `not_null`, which it names as read as nothing.

What this does NOT hold: the other direction, a kept spelling the section
leaves out, which the link reaches (ruling 7.14); the place a spelling is
read at, or its `kind`, since a spelling on the list anywhere passes; a span
in single backticks; a span that holds a backtick, which no dbt spelling
does; anything inside a fenced block, where a `#` line is a comment, not the
heading that ends the block; and the prose around the marks.

The section is found by its marker comment, and EXACTLY ONE marker must exist,
with at least one marked spelling between it and the next heading. A guard that
found nothing to hold would pass, which reads the same as a README that agrees
with the list, so a missing or doubled marker, or a block with no mark, is a
refusal rather than a quiet pass.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

#: The comment that sits under the section's heading. Matched as a line
#: prefix, so the comment can say more after it without moving the anchor.
MARKER = "<!-- kept list: registries/dbt-spelling.yml"

#: A span in exactly two backticks on each side: one backtick more or less on
#: either side is another span, not a mark.
_MARKED = re.compile(r"(?<!`)``([^`]+)``(?!`)")

#: A Markdown heading, which ends the marked block.
_HEADING = re.compile(r"#{1,6}(\s|$)")

#: The start of a line that opens or closes a fenced block.
_FENCES = ("```", "~~~")


class MarkerNotFound(Exception):
    """The README does not carry exactly one marker with a marked spelling below it."""


def marked(readme: str) -> list[str]:
    """Every spelling marked between the marker and the next heading, in order.

    Refuses rather than returning an empty list, because an empty list would
    agree with any kept list.
    """
    lines = readme.splitlines()
    marks = [i for i, line in enumerate(lines) if line.startswith(MARKER)]
    if len(marks) != 1:
        raise MarkerNotFound(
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
    spellings = [found.group(1).strip() for line in block for found in _MARKED.finditer(line)]
    if not spellings:
        raise MarkerNotFound(
            "no spelling is marked between the marker and the next heading, so "
            "the check would agree with any kept list"
        )
    return spellings


def off_the_list(spellings: list[str], kept: list[dict[str, object]]) -> list[str]:
    """Each marked spelling no entry of the kept list carries, once, sorted."""
    on_the_list = {entry["spelling"] for entry in kept}
    return sorted({spelling for spelling in spellings if spelling not in on_the_list})


def kept(registry: Path) -> list[dict[str, object]]:
    """The registry's kept list, read through `scripts/load_registry.py` (#249, ruling 4.2)."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import load_registry

    data: Any = load_registry.load(registry)
    return list(data["kept"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--readme", type=Path, default=REPO_ROOT / "README.md")
    parser.add_argument(
        "--registry", type=Path, default=REPO_ROOT / "registries" / "dbt-spelling.yml"
    )
    args = parser.parse_args(argv)

    try:
        spellings = marked(args.readme.read_text(encoding="utf-8"))
    except MarkerNotFound as exc:
        print("readme-spellings CANNOT CHECK: %s" % exc, file=sys.stderr)
        return 1

    absent = off_the_list(spellings, kept(args.registry))
    if absent:
        print(
            "readme-spellings REFUSED: the README marks spelling(s) the kept list "
            "in %s does not carry:" % args.registry.name,
            file=sys.stderr,
        )
        for spelling in absent:
            print("  - %s" % spelling, file=sys.stderr)
        print(
            "Unmark a spelling the package does not read, or add the spelling to "
            "the kept list in the change that makes the parser read it.",
            file=sys.stderr,
        )
        return 1
    print(
        "readme-spellings OK: all %d marked spelling(s), %d distinct, are on the kept list"
        % (len(spellings), len(set(spellings)))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
