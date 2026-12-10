# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""What each exmergo-dex-core release changed, held to the constants that state it.

`registries/engine-releases.yml` lists the engine behaviours this package
depends on, each with the release that introduced it (#249, ruling 2.5). This
file, for #260:

- **checks the file's shape** with plain assertions: the fields each entry
  carries, their types, no field this file does not know, and the fixed set of
  values `kind` takes (#249, rulings 4.1 and 6.3). The fields and the set live
  here. The file's header states the set too, as a copy, and is held to
  `KINDS` here (#299); `scripts/load_registry.py` reads the header and the
  file, and refuses a key written twice (ruling 4.2);
- **holds the file equal to every `*_FROM` constant** (ruling 7.8), both ways:
  a constant no entry names is red, and so is an entry naming a constant its
  file does not define, or stating another version. A constant is an
  assignment at the top level of a `.py` file under `src/`, `tests/`,
  `examples/` or `scripts/` whose name ends in `_FROM`, so one added anywhere
  there is found without a list. Its value must be a tuple of integers: one
  written any other way is red, not skipped;
- **holds the file equal to `_DECLINED`'s conditions** in
  `tests/test_upstream_contract.py`, both ways: each contract declined under a
  `hasattr(conformance, ...)` condition has exactly one entry naming it, whose
  minor is the one the comment above those conditions gives for it, and an
  entry naming a contract that is not declined so is red. That comment is
  the minors' one home; it gives them in the order of the conditions, and is
  read in that order.

**It imports none of the files it compares.** It reads them as text, so it runs
in the step of `checks.yml` that runs without the engine, and in every other
step that runs `tests/`.

**What it does not see.** A behaviour stated in prose and gated nowhere, such
as a sentence in `CHANGELOG.md`, is held by no one but the person who reads
dex-core's changelog in the change that adds its entry (ruling 5.3). A version
gate written without a `*_FROM` name, such as a bare tuple, is not found. `places` is checked to name tracked files, not to say what the entry
says.
"""

from __future__ import annotations

import copy
from collections import Counter
import importlib.util
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


loader = _load("load_registry")

PATH = loader.REGISTRIES / "engine-releases.yml"
REGISTRY = loader.load(PATH)


# --- The file's shape (#249, rulings 4.1 and 6.3) ---------------------------------

#: The fields each entry must carry, and their types.
REQUIRED = {"id": str, "release": str, "kind": str, "says": str, "places": list}
#: The fields an entry may carry beside those.
OPTIONAL = {"upstream": list, "constants": list, "declined": str}
#: The fields of each item of `constants`.
CONSTANT = {"path": str, "name": str}
#: The fixed set of values `kind` takes.
KINDS = {"changed", "read_at"}
#: How a release is written: three numbers, quoted, so YAML keeps it text.
RELEASE = re.compile(r"\d+\.\d+\.\d+")


def _field_errors(where: str, entry: dict[str, Any]) -> list[str]:
    errors = [f"{where} lacks {field!r}" for field in sorted(set(REQUIRED) - set(entry))]
    errors += [f"{where} has the unknown field {field!r}" for field in sorted(set(entry) - set(REQUIRED) - set(OPTIONAL))]
    types = {**REQUIRED, **OPTIONAL}
    errors += [
        f"{where}.{field} is not a {types[field].__name__}"
        for field, value in entry.items()
        if field in types and not isinstance(value, types[field])
    ]
    return errors


def _value_errors(where: str, entry: dict[str, Any]) -> list[str]:
    errors = []
    if "kind" in entry and entry["kind"] not in KINDS:
        errors.append(f"{where}.kind is {entry['kind']!r}, outside {sorted(KINDS)}")
    if isinstance(entry.get("release"), str) and not RELEASE.fullmatch(entry["release"]):
        errors.append(f"{where}.release is {entry['release']!r}, not three numbers")
    for field in ("places", "upstream"):
        if isinstance(entry.get(field), list) and not all(isinstance(item, str) for item in entry[field]):
            errors.append(f"{where}.{field} holds something other than a string")
    if entry.get("places") == []:
        errors.append(f"{where}.places is empty, so nothing says where the fact was gathered from")
    errors += [
        f"{where}.places names {place!r}, which is not a file in the tree"
        for place in entry.get("places") or []
        if isinstance(place, str) and not (REPO_ROOT / place).is_file()
    ]
    for index, item in enumerate(entry.get("constants") or []):
        if not isinstance(item, dict) or set(item) != set(CONSTANT) or not all(isinstance(v, str) for v in item.values()):
            errors.append(f"{where}.constants[{index}] is not exactly {sorted(CONSTANT)}, each a string")
    return errors


def shape_errors(data: Any) -> list[str]:
    """What is wrong with `data` as the file for engine releases; empty when nothing is."""

    if not isinstance(data, dict) or set(data) != {"entries"} or not isinstance(data["entries"], list):
        return ["the file's top level is not exactly a list under 'entries'"]
    errors: list[str] = []
    seen: set[Any] = set()
    for index, entry in enumerate(data["entries"]):
        where = f"entries[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{where} is not a mapping")
            continue
        errors += _field_errors(where, entry) + _value_errors(where, entry)
        if entry.get("id") in seen:
            errors.append(f"{where}.id {entry['id']!r} is another entry's")
        seen.add(entry.get("id"))
    return errors


def test_the_file_for_engine_releases_has_its_shape():
    assert shape_errors(REGISTRY) == []


#: Each set this file's header may state, by the name its marker gives it.
STATED = {"kind": KINDS}


def test_the_header_states_exactly_the_values_kind_takes():
    """The header's statement of `KINDS` is a copy, held as ruling 7.9 holds
    the guard table's lead-in (#299). Read in the form
    `scripts/load_registry.py` fixes, so a value line outside it is red."""

    text = PATH.read_text(encoding="utf-8")
    assert loader.stated_values(text), "the header states no set, so the comparison held nothing"
    assert loader.stated_errors(text, STATED) == []


_MARKED = "# The values `kind` takes, each saying what `release` means:"


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        (lambda t: t.replace("#   read_at", "#   read_on"), "which takes ['changed', 'read_at']"),
        (lambda t: re.sub(r"#   read_at.*\n(?:#\s{4,}.*\n)*", "", t), "which takes ['changed', 'read_at']"),
        (lambda t: t.replace(_MARKED, "# `kind` says what `release` means:"), "under no marker"),
        (lambda t: t.replace(_MARKED, _MARKED.replace("`kind`", "`sort`")), "`sort`, which takes no fixed set"),
        (lambda t: t.replace(_MARKED, _MARKED + "\n#\n#   changed\n#\n" + _MARKED), "marked a second time"),
        (lambda t: t.replace(_MARKED, "# The values `upstream` takes:\n#\n" + _MARKED), "states no value under it"),
        (lambda t: t.replace("#   read_at   the release", "#   read_on the release"), "neither a value nor its meaning"),
    ],
    ids=[
        "a value outside the set", "a value of the set left out", "a value under no marker",
        "a field with no set", "a field marked twice", "a marker with no value",
        "a value out of form",
    ],
)
def test_the_header_comparison_is_red_on_a_planted_defect(plant, expected):
    text = plant(PATH.read_text(encoding="utf-8"))
    errors = loader.stated_errors(text, STATED)
    assert any(expected in error for error in errors), errors


def _planted(change: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    data = copy.deepcopy(REGISTRY)
    change(data)
    return data


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param(lambda d: d["entries"][0].pop("says"), "entries[0] lacks 'says'", id="a missing field"),
        pytest.param(lambda d: d["entries"][0].update(place=["README.md"]), "entries[0] has the unknown field 'place'", id="a misspelled field"),
        pytest.param(lambda d: d["entries"][0].update(release=1.6), "entries[0].release is not a str", id="a field of the wrong type"),
        pytest.param(lambda d: d["entries"][0].update(kind="fixed"), "entries[0].kind is 'fixed', outside", id="a kind outside its set"),
        pytest.param(lambda d: d["entries"][0].update(release="1.6"), "not three numbers", id="a release of two numbers"),
        pytest.param(lambda d: d["entries"][0].update(places=[]), "entries[0].places is empty", id="an entry with no place"),
        pytest.param(lambda d: d["entries"][0]["places"].append(7), "entries[0].places holds something other than a string", id="a place that is not text"),
        pytest.param(lambda d: d.update(releases=[]), "top level is not exactly a list under 'entries'", id="a top level beside the entries"),
        pytest.param(lambda d: d["entries"][0]["places"].append("CHANGES.md"), "'CHANGES.md', which is not a file", id="a place not in the tree"),
        pytest.param(
            lambda d: next(e for e in d["entries"] if "constants" in e)["constants"].append({"name": "X_FROM"}),
            "is not exactly ['name', 'path']", id="a constant without its file",
        ),
        pytest.param(lambda d: d["entries"].append(copy.deepcopy(d["entries"][0])), "is another entry's", id="an id written twice"),
    ],
)
def test_the_shape_check_refuses_a_planted_defect(change, expected):
    errors = shape_errors(_planted(change))
    assert any(expected in error for error in errors), errors


# --- Held equal to the constants and to `_DECLINED` (#249, ruling 7.8) ------------

#: Where a `*_FROM` constant may be defined.
SCANNED = ("src", "tests", "examples", "scripts")
#: A `*_FROM` constant at a module's top level, whatever its value, and the rest of its line.
FROM = re.compile(r"^([A-Z][A-Z0-9_]*_FROM)\s*(?::[^=\n]*)?=(.*)$", re.MULTILINE)
#: The value a constant must hold: a tuple of integers, then at most a comment.
TUPLE_OF_INTEGERS = re.compile(r"\s*\(([0-9,\s]+)\)\s*(?:#.*)?")
#: The file holding `_DECLINED`.
UPSTREAM_CONTRACT = "tests/test_upstream_contract.py"
#: A contract `_DECLINED` declines under a condition, as that file writes one.
CONDITIONAL = re.compile(r'^if hasattr\(conformance, "(\w+)"\):\n\s+_DECLINED\["\1"\]', re.MULTILINE)
#: A minor, as the comment above the conditions gives it.
MINOR = re.compile(r"~=(\d+)\.(\d+)")


def sources() -> dict[str, str]:
    """Each `.py` file the constants may be defined in, by its path, as text."""

    return {
        path.relative_to(REPO_ROOT).as_posix(): path.read_text(encoding="utf-8")
        for top in SCANNED
        for path in sorted((REPO_ROOT / top).rglob("*.py"))
    }


def _version(value: str) -> tuple[int, ...] | None:
    match = TUPLE_OF_INTEGERS.fullmatch(value)
    return tuple(int(part) for part in match.group(1).replace(" ", "").split(",") if part) if match else None


def constants(texts: dict[str, str]) -> dict[tuple[str, str], tuple[int, ...] | None]:
    """Every `*_FROM` constant, by its file and name, with its version, or `None` where it is not a tuple of integers."""

    return {
        (path, match.group(1)): _version(match.group(2))
        for path, text in texts.items()
        for match in FROM.finditer(text)
    }


def declined(text: str) -> tuple[list[str], list[tuple[int, int]]]:
    """The contracts declined under a condition, in order, and the minors the comment above them gives."""

    names = CONDITIONAL.findall(text)
    start = text.index("_DECLINED: dict")
    first = CONDITIONAL.search(text, start)
    comment = text[start:first.start()] if first else ""
    minors = [(int(major), int(minor)) for line in comment.splitlines() if line.startswith("#:") for major, minor in MINOR.findall(line)]
    return names, minors


def _release(entry: dict[str, Any]) -> tuple[int, ...]:
    return tuple(int(part) for part in entry["release"].split("."))


def _states(release: tuple[int, ...], version: tuple[int, ...]) -> bool:
    """Whether a constant's `version` names `release`: its leading parts, the rest zero."""

    return release[: len(version)] == version and not any(release[len(version):])


def constant_errors(data: dict[str, Any], texts: dict[str, str]) -> list[str]:
    """Where the entries and the `*_FROM` constants disagree, both ways."""

    found = constants(texts)
    named: set[tuple[str, str]] = set()
    errors = [f"{name} in {path} is not a tuple of integers" for (path, name), version in sorted(found.items()) if version is None]
    for entry in data["entries"]:
        for item in entry.get("constants", []):
            key = (item["path"], item["name"])
            named.add(key)
            version = found.get(key, ())
            if key not in found:
                errors.append(f"{entry['id']} names {item['name']} in {item['path']}, which does not define it")
            elif version is not None and not _states(_release(entry), version):
                errors.append(f"{entry['id']} says {entry['release']}, and {item['name']} in {item['path']} says {version}")
    errors += [f"{name} in {path} = {version} is named by no entry" for (path, name), version in sorted(found.items()) if (path, name) not in named]
    return errors


def declined_errors(data: dict[str, Any], text: str) -> list[str]:
    """Where the entries and `_DECLINED`'s conditions disagree, both ways."""

    names, minors = declined(text)
    errors = []
    if len(names) != len(minors):
        errors.append(f"the comment above _DECLINED's conditions gives {len(minors)} minors for {len(names)} conditional entries")
        minors = []
    claims = [entry for entry in data["entries"] if "declined" in entry]
    entries = {entry["declined"]: entry for entry in claims}
    errors += [f"{name} is named by {count} entries" for name, count in sorted(Counter(e["declined"] for e in claims).items()) if count > 1]
    errors += [f"{name} is declined under a condition and named by no entry" for name in names if name not in entries]
    errors += [f"{entry['id']} names {name}, which _DECLINED does not decline under a condition" for name, entry in entries.items() if name not in names]
    errors += [
        f"{entries[name]['id']} says {entries[name]['release']}, and the comment gives ~={minor[0]}.{minor[1]} for {name}"
        for name, minor in zip(names, minors)
        if name in entries and _release(entries[name])[:2] != minor
    ]
    return errors


def test_the_file_states_each_from_constant_and_each_conditional_decline():
    texts = sources()
    assert constants(texts), "no *_FROM constant was found, so the scan read nothing"
    assert declined(texts[UPSTREAM_CONTRACT])[0], "no conditional entry of _DECLINED was found"
    assert constant_errors(REGISTRY, texts) + declined_errors(REGISTRY, texts[UPSTREAM_CONTRACT]) == []


def _swap(texts: dict[str, str], path: str, old: str, new: str) -> dict[str, str]:
    assert texts[path].count(old) == 1, f"the plant's anchor {old!r} is not in {path} exactly once"
    return {**texts, path: texts[path].replace(old, new)}


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        pytest.param(
            lambda t: _swap(t, "tests/test_executor.py", "VALUE_MASKED_FROM = (1, 17, 5)", "VALUE_MASKED_FROM = (1, 17, 6)"),
            "value_masked says 1.17.5, and VALUE_MASKED_FROM", id="a constant at another version",
        ),
        pytest.param(
            lambda t: _swap(t, "tests/test_dex_bridge.py", "FOREIGN_KEY_COVERAGE_FROM = (1, 18, 0)", "FOREIGN_KEY_COVERAGE_FROM = (1, 18, 0)\nREPRINT_FROM = (1, 6)"),
            "REPRINT_FROM in tests/test_dex_bridge.py = (1, 6) is named by no entry", id="a constant with no entry",
        ),
        pytest.param(
            lambda t: _swap(t, "tests/test_dex_bridge.py", "PARITY_FROM = (1, 19, 5)", "PARITIES_FROM = (1, 19, 5)"),
            "reader_parity_marks names PARITY_FROM in tests/test_dex_bridge.py, which does not define it", id="an entry naming no constant",
        ),
        pytest.param(
            lambda t: _swap(t, "tests/test_executor.py", "VALUE_MASKED_FROM = (1, 17, 5)", 'VALUE_MASKED_FROM = "1.17.5"'),
            "VALUE_MASKED_FROM in tests/test_executor.py is not a tuple of integers", id="a constant that is not a tuple",
        ),
        pytest.param(
            lambda t: _swap(t, "tests/test_dex_bridge.py", "FOREIGN_KEY_COVERAGE_FROM = (1, 18, 0)", "FOREIGN_KEY_COVERAGE_FROM = (1,)"),
            "foreign_key_coverage says 1.18.0, and FOREIGN_KEY_COVERAGE_FROM", id="a constant naming a shorter version",
        ),
    ],
)
def test_the_constant_comparison_is_red_on_a_planted_defect(plant, expected):
    errors = constant_errors(REGISTRY, plant(sources()))
    assert any(expected in error for error in errors), errors


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        pytest.param(
            lambda t: t.replace('if hasattr(conformance, "SemanticCatalogSourceContract"):\n    _DECLINED["SemanticCatalogSourceContract"]',
                                'if hasattr(conformance, "SemanticCatalogViewContract"):\n    _DECLINED["SemanticCatalogViewContract"]'),
            "SemanticCatalogViewContract is declined under a condition and named by no entry", id="a conditional entry with no entry",
        ),
        pytest.param(
            lambda t: t.replace("(`~=1.11`)", "(`~=1.12`)"),
            "semantic_catalog_source_contract says 1.11.0, and the comment gives ~=1.12", id="a comment giving another minor",
        ),
        pytest.param(
            lambda t: t.replace("(`~=1.11`)", "(nothing)"),
            "gives 0 minors for 1 conditional entries", id="a comment giving no minor for an entry",
        ),
        pytest.param(
            lambda t: t.replace('if hasattr(conformance, "SemanticCatalogSourceContract"):\n    _DECLINED', 'if True:\n    _DECLINED'),
            "semantic_catalog_source_contract names SemanticCatalogSourceContract, which _DECLINED does not decline", id="an entry naming no condition",
        ),
    ],
)
def test_the_declined_comparison_is_red_on_a_planted_defect(plant, expected):
    text = sources()[UPSTREAM_CONTRACT]
    planted = plant(text)
    assert planted != text, "the plant changed nothing"
    errors = declined_errors(REGISTRY, planted)
    assert any(expected in error for error in errors), errors


def test_a_contract_declined_by_two_entries_is_red():
    data = copy.deepcopy(REGISTRY)
    next(entry for entry in data["entries"] if entry["id"] == "placing_project")["declined"] = "SemanticCatalogSourceContract"
    errors = declined_errors(data, sources()[UPSTREAM_CONTRACT])
    assert "SemanticCatalogSourceContract is named by 2 entries" in errors, errors
