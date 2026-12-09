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
"""

from __future__ import annotations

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
