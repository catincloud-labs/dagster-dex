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
and checks nothing; `pinned` is the checked read.

**The newest** (#250, rulings 7.1 and 8.2; #257). `.github/workflows/dbt-newest.yml`
runs the same checks daily against the newest of each input, which moves, so
it is read unchecked: `newest` resolves each pin's newest revision (`head`, a
default branch's head; `release`, the latest release on GitHub or PyPI) and
this module's command line writes them to a file. Where the environment
variable `NEWEST` names that file, `published` reads each pin there, and
otherwise it is `pinned`. The tests read through `published`.

**A fetch that fails raises `FetchFailed`, naming the pin and the revision**,
as a file whose sha256 is not its pin's raises `PinMismatch`. A file that
arrives and cannot be read as its pin says, a wheel without its member or a
schema that is not JSON, is a `FetchFailed` too. A fetch that failed is not
tried again in the same process: its `FetchFailed` is raised again, so a host
that hangs costs one pin's `ATTEMPTS` per loaded copy of this module, about
three minutes, rather than that once per test that reads it (#278's cold
review, finding 1). Neither is a check's red: the
filer behind the scheduled runs, `scripts/file_upstream_red.py`, reads either
name in a red and files it apart from the checks' reds (#256, comment
7562348618). A check that finds a disagreement writes each finding on its own
line, opening with `FINDING`, which the filer keys on.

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

**The write side** (#250, rulings 1.2, 5.2 and 6.2) validates what this package
writes in dbt's spelling against each pinned schema, with a JSON Schema
validator, and reads each refusal as `Refusal`: the place it sits at, and the
properties it names as `missing` or `unexpected`. `unexempted` is what the
`exempt` list does not cover, and `unused` is an exemption covering nothing
written, so the list is held to what is written in both directions.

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

import argparse
import hashlib
import http.client
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from jsonschema.exceptions import ValidationError
from jsonschema.validators import validator_for

#: Where the pinned files come from, by the `source` field of a pin.
_GITHUB_RAW = "https://raw.githubusercontent.com/{repository}/{revision}/{path}"
_PYPI_RELEASE = "https://pypi.org/pypi/{repository}/{revision}/json"

_PYPI_LATEST = "https://pypi.org/pypi/{repository}/json"

#: How often a fetch is tried before its failure is the run's. A transient
#: refusal from a host is not dbt moving.
ATTEMPTS = 3

#: The environment variable naming a file of revisions to read each pin at in
#: place of its own, unchecked (#257). `published` reads it; every tracked
#: file that writes the name is counted in `tests/test_dbt_spelling.py`
#: (`WRITES_NEWEST`), which a rename here turns red.
NEWEST = "DBT_SPELLING_NEWEST"

#: What opens each line a check writes for one finding, in its assertion's
#: message. `scripts/file_upstream_red.py` holds the same string, and
#: `tests/test_file_upstream_red.py` holds the two equal.
FINDING = "dbt finding:"

#: A commit, written out in full.
_SHA = re.compile(r"[0-9a-f]{40}")

#: Each fetch that failed in this process, by pin, revision and path, as the
#: message its `FetchFailed` carried: raised again rather than tried again.
_FAILED: dict[tuple[str, str, str], str] = {}

#: A test's definition in Jinja: `{% test <name>(<parameters>) %}`.
_TEST_DEFINITION = re.compile(r"\{%-?\s*test\s+(\w+)\s*\((.*?)\)\s*-?%\}", re.DOTALL)


class PinMismatch(Exception):
    """A fetched file whose sha256 is not the one recorded with its pin."""


class FetchFailed(Exception):
    """A pin's file that could not be fetched: its message opens `pin '<name>':`."""


def report(findings: Iterable[str]) -> str:
    """`findings` as an assertion message: one line each, opening with `FINDING`."""

    return "\n".join(f"{FINDING} {finding}" for finding in findings)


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

    Whatever stops the file arriving, a host's refusal after `ATTEMPTS`, an
    answer that is not the release's JSON, or a release without the file, is
    raised as `FetchFailed`.
    """

    at = revision or str(pin["revision"])
    tried = (str(pin["name"]), at, str(pin["path"]))
    if tried in _FAILED:
        raise FetchFailed(_FAILED[tried])
    try:
        return _fetch(pin, at)
    except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as exc:
        _FAILED[tried] = _failure(pin, at, exc)
        raise FetchFailed(_FAILED[tried]) from exc


def _failure(pin: Mapping[str, Any], at: str, exc: Exception) -> str:
    """A `FetchFailed` message: `pin '<name>': <repository> <path> at <revision>: <why>`.
    `scripts/file_upstream_red.py` reads the pin and the revision out of it."""

    return f"pin {pin['name']!r}: {pin['repository']} {pin['path']} at {at}: {exc!r}"


def _fetch(pin: Mapping[str, Any], at: str) -> bytes:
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
    """The text a pin is read for: its `member` inside an archive, or the file.

    A file that cannot be read so, an archive without the member or text that
    is not UTF-8, or a schema that is not JSON, raises `FetchFailed`: the file
    arrived, and what arrived is not what the pin says it holds.
    """

    try:
        if "member" in pin:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                return archive.read(str(pin["member"])).decode("utf-8")
        text = data.decode("utf-8")
        if pin.get("holds") == "schema":
            json.loads(text)
        return text
    except (KeyError, zipfile.BadZipFile, ValueError) as exc:
        raise FetchFailed(_failure(pin, str(pin["revision"]), exc)) from exc


def pinned(pins: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Each pin's text by its name, fetched at its revision and checked first."""

    return {str(pin["name"]): member_text(pin, checked(pin, fetch(pin))) for pin in pins}


def published(pins: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Each pin's text by its name: `pinned`, unless `NEWEST` names a file of
    revisions, when each pin is read at its revision there, unchecked."""

    path = os.environ.get(NEWEST)
    if not path:
        return pinned(pins)
    revisions = json.loads(Path(path).read_text(encoding="utf-8"))
    return {str(pin["name"]): member_text(pin, fetch(pin)) for pin in at_revisions(pins, revisions)}


def at_revisions(pins: Iterable[Mapping[str, Any]], revisions: Mapping[str, Mapping[str, str]]) -> list[dict[str, Any]]:
    """Each pin, moved to its revision in `revisions`, and to its `path` there
    when one is given. A pin `revisions` does not name is refused, so a run
    said to read the newest never reads a pin in its place."""

    moved: list[dict[str, Any]] = []
    for pin in pins:
        name = str(pin["name"])
        if name not in revisions:
            raise LookupError(f"{NEWEST} names no revision for the pin {name!r}; nothing was compared")
        given = revisions[name]
        moved.append({**pin, "revision": given["revision"], "path": given.get("path", pin["path"])})
    return moved


# --- The newest ------------------------------------------------------------------

def _run(*argv: str) -> str:
    return subprocess.run(list(argv), capture_output=True, text=True, timeout=120, check=True).stdout


def commit_of(repository: str, ref: str) -> str:
    """The commit `ref` names in `repository` on GitHub: `HEAD`, a branch, or a
    tag, peeled, read with `git ls-remote`; a full sha is taken as written,
    and a fetch at it is what finds it absent. Nothing found is refused."""

    if _SHA.fullmatch(ref):
        return ref
    wanted = ["HEAD"] if ref == "HEAD" else [f"refs/heads/{ref}", f"refs/tags/{ref}^{{}}", f"refs/tags/{ref}"]
    listed = dict(line.split("\t")[::-1] for line in _run("git", "ls-remote", f"https://github.com/{repository}", *wanted).splitlines() if "\t" in line)
    found = [listed[name] for name in wanted if name in listed]
    if not found:
        raise LookupError(f"{repository} has no branch or tag named {ref!r}")
    return found[0]


def latest_release(repository: str) -> str:
    """The tag of `repository`'s latest release on GitHub, read with `gh`."""

    tag = _run("gh", "api", f"repos/{repository}/releases/latest", "--jq", ".tag_name").strip()
    if not tag:
        raise LookupError(f"{repository} answered no latest release")
    return tag


def pypi_release(repository: str, version: str | None) -> dict[str, str]:
    """A release of `repository` on PyPI, the latest unless `version` names
    one, as its version and its one wheel's file name."""

    url = _PYPI_RELEASE.format(repository=repository, revision=version) if version else _PYPI_LATEST.format(repository=repository)
    release = json.loads(fetch_url(url))
    wheels = [str(file["filename"]) for file in release["urls"] if file["packagetype"] == "bdist_wheel"]
    if len(wheels) != 1:
        raise LookupError(f"{repository} {release['info']['version']} publishes {len(wheels)} wheels, not one")
    return {"revision": str(release["info"]["version"]), "path": wheels[0]}


def _resolve(pin: Mapping[str, Any], ref: str | None) -> dict[str, str]:
    """`pin`'s newest revision, or the one `ref` names, checked to exist."""

    repository = str(pin["repository"])
    if pin["source"] == "pypi":
        return pypi_release(repository, ref)
    if pin["newest"] == "head":
        return {"revision": commit_of(repository, ref or "HEAD")}
    tag = ref or latest_release(repository)
    commit_of(repository, tag)
    return {"revision": tag}


def newest(pins: Iterable[Mapping[str, Any]], at: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """Each pin's newest revision by its name, with what it was pinned at.

    `at` names a ref by repository, read in place of the newest, so a
    dispatch can read a revision of its choosing. Pins sharing a repository
    are resolved once, so both schemas are read at one commit.
    """

    by_repository: dict[str, dict[str, str]] = {}
    found: dict[str, dict[str, str]] = {}
    for pin in pins:
        repository = str(pin["repository"])
        if repository not in by_repository:
            by_repository[repository] = _resolve(pin, at.get(repository))
        found[str(pin["name"])] = {
            **by_repository[repository], "pinned": str(pin["revision"]),
            "repository": repository, "source": str(pin["source"]),
        }
    return found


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


# --- The write side ------------------------------------------------------------

@dataclass(frozen=True)
class Refusal:
    """One error a schema raises on a document this package writes.

    `place` is the error's path with each index written `[]`, in the
    registry's own syntax; `at` keeps the indices. `names` is what the error
    says is wrong, as `("missing", property)` and `("unexpected", property)`
    pairs, read from its innermost errors (`named`). An error naming no
    property, such as a value of the wrong type, has no names, and no
    exemption covers it; nor does one whose deeper errors include such an
    error, which it names `unnamed`.
    """

    schema: str
    write: str
    at: str
    place: str
    validator: str
    names: frozenset[tuple[str, str]]

    def __str__(self) -> str:
        named = ", ".join(f"{kind} {name!r}" for kind, name in sorted(self.names)) or "no property"
        return f"{self.write} against {self.schema}: {self.at}: {self.validator} ({named})"


def place_of(path: Iterable[str | int]) -> str:
    """`['metrics', 0, 'type_params']` -> `$.metrics[].type_params`."""

    return "$" + "".join("[]" if isinstance(part, int) else f".{part}" for part in path)


def at_of(path: Iterable[str | int]) -> str:
    """`['metrics', 0]` -> `$.metrics[0]`."""

    return "$" + "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in path)


def _leaves(error: ValidationError) -> Iterator[ValidationError]:
    """The innermost errors under `error`: itself when it has no context."""

    stack = [error]
    while stack:
        current = stack.pop()
        if current.context:
            stack.extend(current.context)
        else:
            yield current


def _names_of(leaf: ValidationError) -> set[tuple[str, str]]:
    """The properties one innermost error names, computed from the instance."""

    instance = leaf.instance if isinstance(leaf.instance, dict) else {}
    if leaf.validator == "required":
        return {("missing", str(name)) for name in leaf.validator_value if name not in instance}
    if leaf.validator == "additionalProperties":
        schema = leaf.schema if isinstance(leaf.schema, dict) else {}
        properties = schema.get("properties", {})
        patterns = list(schema.get("patternProperties", {}))
        return {
            ("unexpected", str(name))
            for name in instance
            if name not in properties and not any(re.search(pattern, str(name)) for pattern in patterns)
        }
    return set()


def named(error: ValidationError) -> frozenset[tuple[str, str]]:
    """What `error` says is wrong, as the properties its innermost errors name.

    Under a combinator (`anyOf`, `oneOf`) the innermost errors are every
    branch's. Those deeper in the document than `error` itself are the ones
    read when there are any: they say what is wrong inside the value, where
    the errors at its own path say only which branch it did not take.

    A deeper error that names no property, such as a wrong type or a value
    outside an enum, is named `("unnamed", "<validator> at <path>")`, which
    no exemption lists: otherwise a second defect inside an exempted value
    would hide behind the one exempted (#275, cold review finding 1).
    """

    leaves = list(_leaves(error))
    depth = len(error.absolute_path)
    deeper = [leaf for leaf in leaves if len(leaf.absolute_path) > depth]
    names = {name for leaf in (deeper or leaves) for name in _names_of(leaf)}
    names.update(
        ("unnamed", f"{leaf.validator} at {at_of(leaf.absolute_path)}")
        for leaf in deeper
        if not _names_of(leaf)
    )
    return frozenset(names)


def refusals(write: str, document: Any, schemas: Mapping[str, Mapping[str, Any]]) -> list[Refusal]:
    """Every error each schema raises on `document`, which `write` names."""

    found: list[Refusal] = []
    for name, schema in schemas.items():
        validator = validator_for(schema)(schema)
        for error in validator.iter_errors(document):
            path = list(error.absolute_path)
            found.append(Refusal(name, write, at_of(path), place_of(path), str(error.validator), named(error)))
    return sorted(found, key=str)


def _covers(entry: Mapping[str, Any], refusal: Refusal) -> bool:
    """Whether one exemption covers `refusal`: its schema, its write, its
    place, and nothing named that the entry does not name."""

    allowed = {(str(entry["refusal"]), str(name)) for name in entry["properties"]}
    return (
        refusal.schema == entry["schema"]
        and refusal.write in entry["writes"]
        and refusal.place in entry["places"]
        and bool(refusal.names)
        and refusal.names <= allowed
    )


def unexempted(found: Iterable[Refusal], exempt: Sequence[Mapping[str, Any]]) -> list[str]:
    """Each refusal no exemption covers, as a finding."""

    return [str(refusal) for refusal in found if not any(_covers(entry, refusal) for entry in exempt)]


def unused(found: Iterable[Refusal], exempt: Sequence[Mapping[str, Any]]) -> list[str]:
    """Each write, place and property an exemption lists and no refusal it
    covers uses, as a finding: an exemption is held to what is written."""

    refused = list(found)
    findings: list[str] = []
    for index, entry in enumerate(exempt):
        covered = [refusal for refusal in refused if _covers(entry, refusal)]
        used = {
            ("writes", "the write"): {refusal.write for refusal in covered},
            ("places", "the place"): {refusal.place for refusal in covered},
            ("properties", "the property"): {name for refusal in covered for _, name in refusal.names},
        }
        for (field, what), values in used.items():
            findings.extend(
                f"exempt[{index}] lists {what} {value!r}, and no refusal it covers has it"
                for value in entry[field]
                if value not in values
            )
    return findings


# --- The command line ------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    """Write each pin's newest revision to `--out`, as `published` reads it.

    Run by `.github/workflows/dbt-newest.yml` before its checks. A ref the
    run is given (`--at <repository>=<ref>`) is read in place of that
    repository's newest; an empty ref is no ref. `--pin <name>` resolves only
    the pins it names, as a run that reads only those passes. Anything it cannot resolve
    ends the run before a check, and the filer reads that as a run with no
    result.
    """

    parser = argparse.ArgumentParser(description="Resolve the newest of dbt's published files.")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--at", action="append", default=[], metavar="REPOSITORY=REF")
    parser.add_argument("--pin", action="append", default=[], metavar="NAME", help="resolve only these pins")
    args = parser.parse_args(argv)
    at = dict(item.split("=", 1) for item in args.at)

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import load_registry  # the loader beside this file, read only by the command line

    registry = load_registry.load(load_registry.REGISTRIES / "dbt-spelling.yml")
    pins = [pin for pin in registry["pins"] if not args.pin or pin["name"] in args.pin]
    if args.pin and len(pins) != len(set(args.pin)):
        raise LookupError(f"--pin names a pin the registry does not hold: {sorted(args.pin)}")
    found = newest(pins, at)
    args.out.write_text(json.dumps(found, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for name, revision in sorted(found.items()):
        print(f"{name}: {revision['repository']} {revision['revision']} (pinned {revision['pinned']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
