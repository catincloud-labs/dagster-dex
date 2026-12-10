#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Load a file in `registries/`, refusing a key written twice in one mapping.

Every test that reads a registry file reads it through `load` (#249, ruling
4.2). PyYAML keeps the last value of a repeated key and says nothing, so no
check on the loaded data can see the repeat: a second `reason:` on one entry,
or a second entry key in a mapping, would replace the first unseen. This
refuses it while the file is parsed, wherever in the file it sits, and names
the key and the line of its second appearance.

It is the loader alone. What a file must hold is checked by the test that
reads it, with plain assertions (ruling 4.1), so this knows no file's shape.

`stated_values` reads the one form a registry file's header states a
classifying field's values in (#299): a marker line naming the field, then
one line per value. The set's home is the test that reads the file (ruling
6.3), so a header that states it is a copy, and the test holds each stated
set equal to its home (rulings 7.9 and 6.3). A definition line outside a
marked block is refused, so a marker deleted or misspelt cannot leave a
stated set unread; and inside a block that holds a value, every line up to
the bare `#` that ends it is a value or its meaning, or is refused, so a
value written out of form cannot either.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

#: The registries, at the top of the tree (#249, ruling 2.2).
REGISTRIES = Path(__file__).resolve().parent.parent / "registries"


class RepeatedKey(yaml.constructor.ConstructorError):
    """A key written twice in one mapping of a registry file."""


class _Loader(yaml.SafeLoader):
    """`yaml.SafeLoader`, refusing a repeated key in any mapping."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise RepeatedKey(
                    "while constructing a mapping", node.start_mark,
                    f"found the key {key!r} a second time", key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def loads(text: str) -> Any:
    """The data `text` holds, refusing a key written twice in one mapping."""

    return yaml.load(text, Loader=_Loader)


def load(path: Path) -> Any:
    """The data the registry file at `path` holds, as `loads` reads it."""

    return loads(path.read_text(encoding="utf-8"))


#: The line that opens a stated set: ``# The values `<field>` takes`` and, on
#: the same line, anything up to a closing colon. `<field>` is the field's
#: name, after its section's and a dot where the file has sections.
MARKER = re.compile(r"# The values `([a-z_]+(?:\.[a-z_]+)?)` takes\b[^:]*:")
#: A value's line: three spaces, the value, then its meaning after two or more.
_VALUE = re.compile(r"#   ([a-z_]+)(?:\s{2,}\S.*)?")
#: A line continuing a value's meaning, indented six or more spaces, past
#: where a value starts, so a value indented by one or two too many is refused
#: rather than read as meaning. One indented as far as a meaning is not seen.
_CONTINUED = re.compile(r"#\s{6,}\S.*")


class UnreadHeader(ValueError):
    """A registry file's header states a value outside the one form this reads."""


def header(text: str) -> list[str]:
    """The comment lines a registry file opens with, up to its first other line."""

    lines: list[str] = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        lines.append(line.rstrip())
    return lines


def stated_values(text: str) -> dict[str, list[str]]:
    """Each field whose values the header of `text` states, with those values
    in the order written. A value line in no marked block, a line in a block
    that is neither a value nor its meaning, a marker with no value under it,
    or a field marked twice is refused with `UnreadHeader`."""

    stated: dict[str, list[str]] = {}
    field: str | None = None
    for number, line in enumerate(header(text), start=1):
        opened = MARKER.fullmatch(line)
        if opened:
            if opened.group(1) in stated:
                raise UnreadHeader(f"line {number}: `{opened.group(1)}` is marked a second time")
            field = opened.group(1)
            stated[field] = []
            continue
        value = _VALUE.fullmatch(line)
        if value and field is not None:
            stated[field].append(value.group(1))
        elif value:
            raise UnreadHeader(f"line {number}: {line!r} states a value under no marker")
        elif line == "#" and field is not None and not stated[field]:
            continue
        elif field is not None and stated[field] and _CONTINUED.fullmatch(line):
            continue
        elif field is not None and stated[field] and line != "#":
            raise UnreadHeader(f"line {number}: {line!r} is in a marked block and is neither a value nor its meaning")
        else:
            field = None
    empty = sorted(name for name, values in stated.items() if not values)
    if empty:
        raise UnreadHeader(f"a marker states no value under it: {empty}")
    return stated


def stated_errors(text: str, sets: dict[str, set[str]]) -> list[str]:
    """How the sets the header of `text` states differ from `sets`, each set by
    its marked name; empty when each stated set is exactly its set, once each.
    A header need not state every set, so a set it leaves out is no error."""

    try:
        stated = stated_values(text)
    except UnreadHeader as exc:
        return [str(exc)]
    errors: list[str] = []
    for field, values in stated.items():
        held = sets.get(field)
        if held is None:
            errors.append(f"the header states values for `{field}`, which takes no fixed set")
        elif sorted(values) != sorted(held):
            errors.append(f"the header states {values} for `{field}`, which takes {sorted(held)}")
    return errors
