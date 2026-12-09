#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""dbt's spelling, as this package reads it, compared with dbt's published sources.

`registries/dbt-spelling.yml` holds three registries (#249, ruling 2.1): the
`kept` list of the dbt spellings this package reads, and where it reads each;
the `ignored` list of the ones it leaves unread on purpose, each with its
reason; and the `pins` of the published files they are compared with. This
module fetches the pinned files and compares; `tests/test_dbt_spelling.py`
runs it on every pull request (#250, rulings 6.1, 6.3 and 7.4).

**Fetched, never copied** (#250, ruling 8.1). Nothing of dbt's is tracked
here: `latest_fusion` holds bytes outside ASCII, which this repository refuses.
Each file is fetched at its pinned revision and checked against the sha256
recorded beside its pin before anything reads it. `fetch` takes any revision
and checks nothing, so a run against the newest (#257) reuses it; `pinned`
is the checked read.

**The comparisons are pure functions of what they are handed**, so a test can
hand them a planted copy of a schema or a definition after the sha256 check
and see them go red.

- `read_side`, for each place a kept `key` is read at: a key either schema
  names there that is on neither list, and a kept key neither schema names
  (#250, ruling 6.1); and a kept `value` or `default` that no enum at its
  place holds. A
  kept entry marked `allowed_by_neither` is red the other way round: when a
  schema comes to allow it.
- `inputs`, for each kept `test`: the test is defined in a pinned
  definition, each input read is a parameter of it, and each other parameter
  is on the ignored list (#250, ruling 6.3).

A `form` (`ref()`, `source()`) is compared with nothing published: no schema
constrains the text of `to:` or `model:`, and `latest` gives the two only as
`examples`. Its contract cases hold it to the parser alone.

**What a schema allows at a place** is the keys it names there under
`properties`, followed through `$ref`, `anyOf`, `oneOf`, `allOf` and the
`then` and `else` of a conditional. A place a schema leaves open, through
`patternProperties` or an `additionalProperties` schema, allows no key by
name, so a kept key allowed only that way reads as allowed by neither. It is
an approximation of JSON Schema: where `properties` names a key, a
`patternProperties` that also matches it is not read. Neither pinned schema
has such a pair at a place this reads.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import re
import time
import urllib.request
import zipfile
from collections.abc import Iterable, Mapping
from typing import Any

#: Where the pinned files come from, by the `source` field of a pin.
_GITHUB_RAW = "https://raw.githubusercontent.com/{repository}/{revision}/{path}"
_PYPI_RELEASE = "https://pypi.org/pypi/{repository}/{revision}/json"

#: How often a fetch is tried before its failure is the run's. A transient
#: refusal from a host is not dbt moving.
ATTEMPTS = 3

#: A test's definition in Jinja: `{% test <name>(<parameters>) %}`.
_TEST_DEFINITION = re.compile(r"\{%-?\s*test\s+(\w+)\s*\((.*?)\)\s*-?%\}", re.DOTALL)


class PinMismatch(Exception):
    """A fetched file whose sha256 is not the one recorded with its pin."""


def fetch_url(url: str) -> bytes:
    """The bytes at `url`, tried `ATTEMPTS` times before the error is raised."""

    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return bytes(response.read())
        except (OSError, http.client.HTTPException):
            if attempt == ATTEMPTS:
                raise
            time.sleep(2 * attempt)
    raise AssertionError("unreachable: the last attempt returns or raises")


def fetch(pin: Mapping[str, Any], revision: str | None = None) -> bytes:
    """The file `pin` names, at `revision` or else at the pin's own, unchecked.

    For a `pypi` pin, `path` is a file of the release and the result is that
    file's bytes; `member` names the file inside it, read by `member_text`.
    At another revision a `pypi` pin's `path` names another file, so a caller
    reading the newest release passes `path` through a pin of its own.
    """

    at = revision or str(pin["revision"])
    if pin["source"] == "github":
        return fetch_url(_GITHUB_RAW.format(repository=pin["repository"], revision=at, path=pin["path"]))
    release = json.loads(fetch_url(_PYPI_RELEASE.format(repository=pin["repository"], revision=at)))
    for file in release["urls"]:
        if file["filename"] == pin["path"]:
            return fetch_url(str(file["url"]))
    raise LookupError(f"{pin['repository']} {at} publishes no file named {pin['path']}")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checked(pin: Mapping[str, Any], data: bytes) -> bytes:
    """`data`, once its sha256 is the one recorded with `pin`; else `PinMismatch`."""

    found = sha256(data)
    if found != pin["sha256"]:
        raise PinMismatch(
            f"pin {pin['name']!r}: {pin['repository']} {pin['path']} at {pin['revision']} "
            f"has sha256 {found}, and the pin records {pin['sha256']}; nothing was compared"
        )
    return data


def member_text(pin: Mapping[str, Any], data: bytes) -> str:
    """The text a pin is read for: its `member` inside an archive, or the file."""

    if "member" in pin:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.read(str(pin["member"])).decode("utf-8")
    return data.decode("utf-8")


def pinned(pins: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Each pin's text by its name, fetched at its revision and checked first."""

    return {str(pin["name"]): member_text(pin, checked(pin, fetch(pin))) for pin in pins}


# --- Places --------------------------------------------------------------------

def segments(place: str) -> list[str]:
    """`$.models[].columns[]` -> `['models[]', 'columns[]']`; `$` -> `[]`."""

    if not place.startswith("$"):
        raise ValueError(f"{place!r} is not a path from the document root")
    return [part for part in place[1:].split(".") if part]


def _branches(schema: Mapping[str, Any], node: Any) -> list[Mapping[str, Any]]:
    """Every subschema `node` stands for, through references, combinators and conditionals."""

    found: list[Mapping[str, Any]] = []
    stack = [node]
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if not isinstance(current, dict) or id(current) in seen:
            continue
        seen.add(id(current))
        found.append(current)
        if "$ref" in current:
            target: Any = schema
            for part in str(current["$ref"]).lstrip("#/").split("/"):
                target = target[part]
            stack.append(target)
        for combinator in ("anyOf", "oneOf", "allOf"):
            stack.extend(current.get(combinator, []))
        stack.extend(current[branch] for branch in ("then", "else") if branch in current)
    return found


def _named(branch: Mapping[str, Any], name: str) -> list[Any]:
    """What `branch` says of the value under `name`, as JSON Schema chooses it."""

    properties = branch.get("properties", {})
    if name in properties:
        return [properties[name]]
    patterns = [sub for pattern, sub in branch.get("patternProperties", {}).items() if re.search(pattern, name)]
    if patterns:
        return patterns
    extra = branch.get("additionalProperties")
    return [extra] if isinstance(extra, dict) else []


def nodes_at(schema: Mapping[str, Any], place: str) -> list[Any]:
    """The subschemas that describe the value at `place`."""

    nodes: list[Any] = [schema]
    for segment in segments(place):
        name, items = (segment[:-2], True) if segment.endswith("[]") else (segment, False)
        nodes = [sub for node in nodes for branch in _branches(schema, node) for sub in _named(branch, name)]
        if items:
            nodes = [branch["items"] for node in nodes for branch in _branches(schema, node) if isinstance(branch.get("items"), dict)]
    return nodes


def keys_at(schema: Mapping[str, Any], place: str) -> set[str]:
    """The keys `schema` names under `properties` for a mapping at `place`."""

    return {
        str(key)
        for node in nodes_at(schema, place)
        for branch in _branches(schema, node)
        for key in branch.get("properties", {})
    }


def values_at(schema: Mapping[str, Any], place: str) -> set[str]:
    """The values an `enum` or `const` at `place` names."""

    found: set[str] = set()
    for node in nodes_at(schema, place):
        for branch in _branches(schema, node):
            found.update(str(value) for value in branch.get("enum", []))
            if "const" in branch:
                found.add(str(branch["const"]))
    return found


# --- Definitions ---------------------------------------------------------------

def _split_parameters(text: str) -> list[str]:
    """Top-level comma-separated parameters, each without its default."""

    parts: list[str] = []
    depth, start = 0, 0
    for index, char in enumerate(text):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return [part.split("=", 1)[0].strip() for part in parts if part.strip()]


def test_definitions(text: str) -> dict[str, list[str]]:
    """Each `{% test <name>(<parameters>) %}` in `text`, as its parameters."""

    return {match.group(1): _split_parameters(match.group(2)) for match in _TEST_DEFINITION.finditer(text)}


# --- The comparisons -----------------------------------------------------------

def _on_a_list(registry: Mapping[str, Any], place: str) -> set[str]:
    """The spellings either list holds at `place`.

    The keys beside a test's name are its inputs, so at a place whose last
    segment names a test, that test's inputs on either list count as listed:
    the input comparison, not this one, holds them.
    """

    entries = [*registry["kept"], *registry["ignored"]]
    last = segments(place)[-1] if segments(place) else ""
    listed = {str(entry["spelling"]) for entry in entries if place in entry["places"]}
    listed.update(str(entry["spelling"]) for entry in entries if entry["kind"] == "input" and last in entry["places"])
    return listed


def _kept_finding(entry: Mapping[str, Any], place: str, allowed: bool) -> list[str]:
    """A kept key or value against what the schemas allow at `place`.

    Red both ways around the `allowed_by_neither` mark: a kept spelling
    neither schema allows is red unless marked, and a marked one a schema
    comes to allow is red too, since its mark then states a falsehood.
    """

    marked = "allowed_by_neither" in entry
    what = f"the kept {entry['kind']} {entry['spelling']!r}"
    if not allowed and not marked:
        return [f"{place}: {what} is allowed by neither schema"]
    if allowed and marked:
        return [f"{place}: {what} is marked as allowed by neither schema, and a schema allows it"]
    return []


def read_side(registry: Mapping[str, Any], schemas: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """What the kept and ignored lists disagree with the schemas about, as findings."""

    findings: list[str] = []
    kept = registry["kept"]
    places = sorted({place for entry in kept if entry["kind"] == "key" for place in entry["places"]})
    for place in places:
        named = {name: keys_at(schema, place) for name, schema in schemas.items()}
        allowed = set().union(*named.values())
        for key in sorted(allowed - _on_a_list(registry, place)):
            by = ", ".join(name for name, keys in named.items() if key in keys)
            findings.append(f"{place}: {key!r} is allowed by {by}, and is on neither list")
        for entry in kept:
            if entry["kind"] == "key" and place in entry["places"]:
                findings.extend(_kept_finding(entry, place, entry["spelling"] in allowed))
    for entry in kept:
        if entry["kind"] not in ("value", "default"):
            continue
        for place in entry["places"]:
            allowed_here = any(entry["spelling"] in values_at(schema, place) for schema in schemas.values())
            findings.extend(_kept_finding(entry, place, allowed_here))
    return findings


def inputs(registry: Mapping[str, Any], definitions: Mapping[str, list[str]]) -> list[str]:
    """What the kept and ignored lists disagree with the tests' definitions about."""

    findings: list[str] = []
    for test in sorted({str(entry["spelling"]) for entry in registry["kept"] if entry["kind"] == "test"}):
        if test not in definitions:
            findings.append(f"the kept test {test!r} is defined in no pinned definition")
            continue
        parameters = set(definitions[test])
        read = {str(e["spelling"]) for e in registry["kept"] if e["kind"] == "input" and test in e["places"]}
        ignored = {str(e["spelling"]) for e in registry["ignored"] if e["kind"] == "input" and test in e["places"]}
        findings.extend(f"{test}: the input {name!r} is read and is no parameter of its definition" for name in sorted(read - parameters))
        findings.extend(f"{test}: the parameter {name!r} is on neither list" for name in sorted(parameters - read - ignored))
    return findings
