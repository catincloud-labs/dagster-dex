# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The dbt keys this package reads, held to the parser and to dbt's published files.

`registries/dbt-spelling.yml` lists the dbt spellings this package reads and
where (`kept`), the ones it leaves unread on purpose (`ignored`), and the pins
of the published files both are compared with. This file, for #255:

- **checks the file's shape** with plain assertions: the fields each entry
  carries, their types, no field this file does not know, and a fixed set of
  values for each field that classifies (#249, rulings 4.1 and 6.3). The sets
  and the fields live here. The file's header states some of the sets too, as
  copies, and each it states is held to its set here (#299). The file is read
  through `scripts/load_registry.py`, which reads the header as well and
  refuses a key written twice (ruling 4.2);
- **holds each kept spelling to the parser, at each place it is listed**
  (#250, ruling 5.1): a base document holding the spelling there is read
  twice, as written and with the spelling renamed there alone, and the two
  readings must differ. A spelling the parser stops reading there reads the
  same both ways, and its case goes red;
- **compares both lists with the pinned files**, fetched at their revisions
  and checked against the sha256 beside each pin (#250, rulings 6.1, 6.3 and
  8.1), through `scripts/dbt_spelling.py`, which says what each comparison
  reads;
- **shows each arm of those comparisons fire** on a copy of a pinned file
  planted after its sha256 check, and the fetch refuse a file whose sha256 is
  not its pin's.

**It needs the network**, for the pinned files, and runs wherever the suite
runs, `suite` among them, so the `tests` gate requires it with no ruleset
change (#250, ruling 7.4). Nothing of dbt's is tracked here (ruling 8.1).

**What it does not see.** The schemas say which keys dbt allows, not what dbt
does with them; a key read where no schema names one is listed with its mark,
`allowed_by_neither`. A test's input is compared with its definition's
parameters, not with how the test uses it. A `form` is held to the parser
alone. And the contract cases read the parser through `dagster_dex`'s three
parse functions, so a spelling read elsewhere in the package is not listed.
"""

from __future__ import annotations

import copy
import dataclasses
import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from dagster_dex import declarations

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


loader = _load("load_registry")
dbt_spelling = _load("dbt_spelling")

PATH = loader.REGISTRIES / "dbt-spelling.yml"
REGISTRY = loader.load(PATH)


# --- The file's shape (#249, rulings 4.1 and 6.3) ---------------------------------

#: The fields each entry of a section must carry, and their types.
REQUIRED = {
    "pins": {
        "name": str, "holds": str, "source": str, "newest": str,
        "repository": str, "revision": str, "path": str, "sha256": str,
    },
    "kept": {"spelling": str, "kind": str, "places": list, "read_by": str, "reads": str},
    "ignored": {"spelling": str, "kind": str, "places": list, "reason": str},
    "exempt": {
        "part": str, "schema": str, "writes": list, "places": list,
        "refusal": str, "properties": list, "reason": str,
    },
}
#: The fields an entry may carry beside those.
OPTIONAL = {
    "pins": {"member": str},
    "kept": {"allowed_by_neither": str},
    "ignored": {},
    "exempt": {},
}
#: The kinds the read side compares with the schemas, so the only kinds
#: `allowed_by_neither` can mark.
MARKABLE = {"key", "value", "default"}
#: The fixed set of values each field that classifies takes.
CLASSIFYING = {
    ("pins", "holds"): {"schema", "definition"},
    ("pins", "source"): {"github", "pypi"},
    ("pins", "newest"): {"head", "release"},
    ("kept", "kind"): {"key", "value", "default", "test", "input", "form"},
    ("ignored", "kind"): {"key", "input"},
    ("exempt", "part"): {"builders_defaults", "older_semantic_spelling"},
    ("exempt", "refusal"): {"missing", "unexpected"},
}
#: The fields that hold a list of strings, each of which must hold one.
LISTS = ("places", "writes", "properties")


def _entry_errors(section: str, index: int, entry: Any) -> list[str]:
    where = f"{section}[{index}]"
    if not isinstance(entry, dict):
        return [f"{where} is not a mapping"]
    required, optional = REQUIRED[section], OPTIONAL[section]
    errors = [f"{where} lacks {field!r}" for field in sorted(set(required) - set(entry))]
    errors += [f"{where} has the unknown field {field!r}" for field in sorted(set(entry) - set(required) - set(optional))]
    types = {**required, **optional}
    for field, value in entry.items():
        if field in types and not isinstance(value, types[field]):
            errors.append(f"{where}.{field} is not a {types[field].__name__}")
        if (section, field) in CLASSIFYING and value not in CLASSIFYING[(section, field)]:
            errors.append(f"{where}.{field} is {value!r}, outside {sorted(CLASSIFYING[(section, field)])}")
    for field in LISTS:
        if isinstance(entry.get(field), list) and not all(isinstance(p, str) for p in entry[field]):
            errors.append(f"{where}.{field} holds something other than a string")
        if entry.get(field) == []:
            errors.append(f"{where}.{field} is empty, so nothing would hold the entry")
    if "allowed_by_neither" in entry and entry.get("kind") not in MARKABLE:
        errors.append(f"{where} marks a {entry.get('kind')!r} allowed_by_neither, which only a schema comparison reads")
    return errors


def shape_errors(data: Any) -> list[str]:
    """What is wrong with `data` as the file for dbt's spelling; empty when nothing is."""

    if not isinstance(data, dict) or set(data) != set(REQUIRED):
        return [f"the file's top level is not exactly {sorted(REQUIRED)}"]
    errors: list[str] = []
    for section in REQUIRED:
        if not isinstance(data[section], list):
            errors.append(f"{section} is not a list")
            continue
        for index, entry in enumerate(data[section]):
            errors += _entry_errors(section, index, entry)
    schemas = {pin["name"] for pin in data["pins"] if isinstance(pin, dict) and pin.get("holds") == "schema"}
    errors += [
        f"exempt[{index}].schema is {entry.get('schema')!r}, which names no schema pin"
        for index, entry in enumerate(data["exempt"])
        if isinstance(entry, dict) and entry.get("schema") not in schemas
    ]
    if errors:
        return errors
    listed = Counter(
        (entry["spelling"], entry["kind"] == "input", place)
        for entry in [*data["kept"], *data["ignored"]]
        for place in entry["places"]
    )
    return [f"{name!r} at {place} is listed {count} times" for (name, _, place), count in sorted(listed.items()) if count > 1]


def test_the_file_for_dbts_spelling_has_its_shape():
    assert shape_errors(REGISTRY) == []


def _planted(change: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    data = copy.deepcopy(REGISTRY)
    change(data)
    return data


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param(lambda d: d["ignored"][0].pop("reason"), "ignored[0] lacks 'reason'", id="a missing field"),
        pytest.param(lambda d: d["kept"][0].update(read=1), "kept[0] has the unknown field 'read'", id="an unknown field"),
        pytest.param(lambda d: d["pins"][0].update(revision=1.5), "pins[0].revision is not a str", id="a field of the wrong type"),
        pytest.param(lambda d: d["kept"][0].update(kind="keys"), "kept[0].kind is 'keys', outside", id="a value outside its set"),
        pytest.param(
            lambda d: d["ignored"].append({"spelling": "columns", "kind": "key", "places": ["$.models[]"], "reason": "x"}),
            "'columns' at $.models[] is listed 2 times", id="a spelling on both lists",
        ),
        pytest.param(lambda d: d["kept"][0].update(places=[]), "kept[0].places is empty", id="an entry with no place"),
        pytest.param(lambda d: d["exempt"][0].update(schema="1.7"), "names no schema pin", id="an exemption naming no schema"),
        pytest.param(
            lambda d: next(e for e in d["kept"] if e["kind"] == "test").update(allowed_by_neither="x"),
            "allowed_by_neither, which only a schema comparison reads", id="a mark on a kind no schema judges",
        ),
    ],
)
def test_the_shape_check_refuses_a_planted_defect(change, expected):
    errors = shape_errors(_planted(change))
    assert any(expected in error for error in errors), errors


def test_the_header_states_exactly_the_values_each_set_it_names_takes():
    """Each set the header states is a copy of its set in `CLASSIFYING`, held
    as ruling 7.9 holds the guard table's lead-in (#299). A header need not
    state every set. The reader and its refusals are calibrated in
    `tests/test_engine_releases.py`, which runs where there is no network."""

    text = PATH.read_text(encoding="utf-8")
    stated = {f"{section}.{field}": values for (section, field), values in CLASSIFYING.items()}
    assert loader.stated_values(text), "the header states no set, so the comparison held nothing"
    assert loader.stated_errors(text, stated) == []


def test_the_loader_refuses_a_key_written_twice():
    with pytest.raises(loader.RepeatedKey, match="'reason' a second time"):
        loader.loads("ignored:\n  - spelling: x\n    reason: one\n    reason: two\n")


# --- Each kept spelling, held to the parser (#250, ruling 5.1) -------------------

BASE_DECLARATIONS = """
models:
  - name: grain_old
    tests:
      - unique_combination_of_columns:
          combination_of_columns: [a1, a2]
      - unique_combination_of_columns:
          arguments:
            combination_of_columns: [b1, b2]
      - test_name: unique_combination_of_columns
        combination_of_columns: [c1, c2]
      - test_name: unique_combination_of_columns
        arguments:
          combination_of_columns: [d1, d2]
  - name: grain_new
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a1, a2]
      - unique_combination_of_columns:
          arguments:
            combination_of_columns: [b1, b2]
      - test_name: unique_combination_of_columns
        combination_of_columns: [c1, c2]
      - test_name: unique_combination_of_columns
        arguments:
          combination_of_columns: [d1, d2]
  - name: columns_old
    columns:
      - name: k
        tests:
          - unique
          - relationships:
              to: ref('one')
              field: id1
          - relationships:
              arguments:
                to: source('erp', 'two')
                field: id2
          - test_name: relationships
            to: ref('three')
            field: id3
          - test_name: relationships
            arguments:
              to: source('erp', 'four')
              field: id4
  - name: columns_new
    columns:
      - name: k
        data_tests:
          - unique
          - relationships:
              to: ref('one')
              field: id1
          - relationships:
              arguments:
                to: source('erp', 'two')
                field: id2
          - test_name: relationships
            to: ref('three')
            field: id3
          - test_name: relationships
            arguments:
              to: source('erp', 'four')
              field: id4
"""

BASE_SOURCES = """
sources:
  - name: erp
    schema: raw
    tables:
      - name: calendar
        columns:
          - name: day
"""

BASE_SEMANTICS = """
semantic_models:
  - name: orders
    model: ref('fct_orders')
    dimensions:
      - name: status
        type: categorical
        expr: status
    measures:
      - name: total
        type: categorical
        expr: amount
metrics:
  - name: revenue
    type: simple
    type_params:
      measure: total
  - name: margin
    type: derived
    type_params:
      measure: total
"""

#: The test lists a test entry is read from.
TEST_LISTS = ("$.models[].tests[]", "$.models[].data_tests[]", "$.models[].columns[].tests[]", "$.models[].columns[].data_tests[]")


def _parse(text: str, top: str) -> str:
    """What the parser reads from `text`, leaving out two things that move
    with any rename, read or not: the notes, which quote the keys of an entry
    they skip, and each definition's hash, taken over the whole entry."""

    if top == "sources":
        result: Any = declarations.parse_source_declarations({"reader": text})
    elif top in ("semantic_models", "metrics"):
        result = declarations.parse_semantics({"base": text})
    else:
        result = declarations.parse_declarations({"base": text})
    read = [[{k: v for k, v in dataclasses.asdict(item).items() if k != "definition_sha"} for item in part] for part in result[:-1]]
    return json.dumps(read, sort_keys=True, default=str)


def _walk(document: Any, place: str) -> list[Any]:
    """The values at `place` in `document`."""

    nodes = [document]
    for segment in dbt_spelling.segments(place):
        name = segment[:-2] if segment.endswith("[]") else segment
        nodes = [node[name] for node in nodes if isinstance(node, dict) and name in node]
        if segment.endswith("[]"):
            nodes = [item for node in nodes if isinstance(node, list) for item in node]
    return nodes


def _test_payloads(document: Any, test: str) -> list[dict[str, Any]]:
    """Each mapping a test named `test` has its inputs in: beside its name, and under `arguments:`."""

    found: list[dict[str, Any]] = []
    for entry in (entry for place in TEST_LISTS for entry in _walk(document, place)):
        payload: Any = None
        if isinstance(entry, dict) and entry.get("test_name") == test:
            payload = entry
        elif isinstance(entry, dict) and len(entry) == 1:
            (name, value), = entry.items()
            payload = value if name == test or str(name).endswith(f".{test}") else None
        if isinstance(payload, dict):
            found.append(payload)
            found += [payload["arguments"]] if isinstance(payload.get("arguments"), dict) else []
    return found


def _rename_key(mappings: list[Any], key: str) -> None:
    for mapping in mappings:
        if isinstance(mapping, dict) and key in mapping:
            mapping[f"x_{key}"] = mapping.pop(key)


def _rename_test(document: Any, place: str, test: str) -> None:
    for tests in _walk(document, place[:-2]):
        for index, entry in enumerate(tests if isinstance(tests, list) else []):
            if entry == test:
                tests[index] = f"x_{test}"
            elif isinstance(entry, dict) and entry.get("test_name") == test:
                entry["test_name"] = f"x_{test}"
            elif isinstance(entry, dict) and len(entry) == 1 and test in entry:
                entry[f"x_{test}"] = entry.pop(test)


def _rename_value(mappings: list[Any], key: str, value: str) -> None:
    for mapping in mappings:
        if isinstance(mapping, dict) and mapping.get(key) == value:
            mapping[key] = f"x_{value}"


def _without_default(mappings: list[Any], key: str, value: str) -> None:
    for mapping in mappings:
        if isinstance(mapping, dict) and mapping.get(key) == value:
            del mapping[key]


def _rename_form(mappings: list[Any], key: str, form: str) -> None:
    """`ref(` -> `refx(`: a prefix would leave `ref(` inside, which an unanchored search still finds."""

    for mapping in mappings:
        if isinstance(mapping, dict) and isinstance(mapping.get(key), str):
            mapping[key] = mapping[key].replace(f"{form}(", f"{form}x(")


def _renamed(document: Any, entry: dict[str, Any], place: str) -> Any:
    """`document` with `entry`'s spelling renamed at `place`, and nowhere else;
    a `default` is removed instead."""

    renamed = copy.deepcopy(document)
    name, kind = entry["spelling"], entry["kind"]
    if kind == "key":
        _rename_key(_walk(renamed, place), name)
    elif kind == "test":
        _rename_test(renamed, place, name)
    elif kind == "input":
        _rename_key(_test_payloads(renamed, place), name)
    elif kind == "value":
        parent, key = place.rsplit(".", 1)
        _rename_value(_walk(renamed, parent), key, name)
    elif kind == "default":
        parent, key = place.rsplit(".", 1)
        _without_default(_walk(renamed, parent), key, name)
    elif place.startswith("$"):
        parent, key = place.rsplit(".", 1)
        _rename_form(_walk(renamed, parent), key, name)
    else:
        test, key = place.split(".", 1)
        _rename_form(_test_payloads(renamed, test), key, name)
    return renamed


def _top(entry: dict[str, Any], place: str) -> str:
    if place == "$":
        return str(entry["spelling"])
    return dbt_spelling.segments(place)[0].removesuffix("[]") if place.startswith("$") else "models"


KEPT_PLACES = [
    pytest.param(entry, place, id=f"{entry['kind']}:{entry['spelling']}@{place}")
    for entry in REGISTRY["kept"]
    for place in entry["places"]
]


@pytest.mark.parametrize(("entry", "place"), KEPT_PLACES)
def test_the_parser_reads_each_kept_spelling_where_the_list_says(entry, place):
    top = _top(entry, place)
    text = {"sources": BASE_SOURCES, "semantic_models": BASE_SEMANTICS, "metrics": BASE_SEMANTICS}.get(top, BASE_DECLARATIONS)
    document = yaml.safe_load(text)
    renamed = _renamed(document, entry, place)
    # The positive control: the base document holds the spelling there, or
    # renaming it changes nothing and the comparison below proves nothing.
    assert renamed != document, f"the base document holds no {entry['spelling']!r} at {place}"
    if entry["kind"] == "default":
        # A default is not compared, so renaming it shows nothing: the case
        # removes it, and the parser must read the same as with it written.
        assert _parse(yaml.safe_dump(document), top) == _parse(yaml.safe_dump(renamed), top), (
            f"the parser does not assume {entry['spelling']!r} where {place} is not written"
        )
    else:
        assert _parse(yaml.safe_dump(document), top) != _parse(yaml.safe_dump(renamed), top), (
            f"the parser reads {entry['spelling']!r} at {place} no differently from a key it does not know"
        )
    assert callable(getattr(declarations, entry["read_by"], None)), f"no function {entry['read_by']!r} in the parser"


# --- The pinned files, and the comparisons (#250, rulings 6.1, 6.3 and 8.1) ------

@pytest.fixture(scope="module")
def published() -> dict[str, str]:
    """Each pin's text, fetched at its revision and checked against its sha256,
    or at the newest where the daily run says so (#257)."""

    return dbt_spelling.published(REGISTRY["pins"])


@pytest.fixture
def schemas(published: dict[str, str]) -> dict[str, Any]:
    return {pin["name"]: json.loads(published[pin["name"]]) for pin in REGISTRY["pins"] if pin["holds"] == "schema"}


@pytest.fixture
def definitions(published: dict[str, str]) -> dict[str, str]:
    return {pin["name"]: published[pin["name"]] for pin in REGISTRY["pins"] if pin["holds"] == "definition"}


def _definitions(texts: dict[str, str]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for text in texts.values():
        found.update(dbt_spelling.test_definitions(text))
    return found


def test_every_key_the_schemas_allow_where_a_kept_key_is_read_is_on_a_list(schemas):
    findings = dbt_spelling.read_side(REGISTRY, schemas)
    assert findings == [], dbt_spelling.report(findings)


def test_every_parameter_of_a_kept_test_is_on_a_list(definitions):
    findings = dbt_spelling.inputs(REGISTRY, _definitions(definitions))
    assert findings == [], dbt_spelling.report(findings)


def test_a_fetched_file_whose_sha256_is_not_its_pins_is_refused():
    pin = dict(next(pin for pin in REGISTRY["pins"] if pin["name"] == "dbt-utils"))
    pin["sha256"] = "0" * 64
    with pytest.raises(dbt_spelling.PinMismatch, match="nothing was compared"):
        dbt_spelling.pinned([pin])


def _properties(schema: Any, place: str) -> list[dict[str, Any]]:
    return [
        branch["properties"]
        for node in dbt_spelling.nodes_at(schema, place)
        for branch in dbt_spelling._branches(schema, node)
        if "properties" in branch
    ]


def _enums(schema: Any, place: str) -> list[list[Any]]:
    return [branch["enum"] for node in dbt_spelling.nodes_at(schema, place) for branch in dbt_spelling._branches(schema, node) if "enum" in branch]


def _plant_key(schemas: dict[str, Any]) -> None:
    _properties(schemas["latest"], "$.models[]")[0]["x_planted"] = {"type": "string"}


def _drop_kept_key(schemas: dict[str, Any]) -> None:
    for schema in schemas.values():
        for properties in _properties(schema, "$.models[]"):
            properties.pop("columns", None)


def _drop_kept_value(schemas: dict[str, Any]) -> None:
    for schema in schemas.values():
        for enum in _enums(schema, "$.semantic_models[].dimensions[].type"):
            enum[:] = [value for value in enum if value != "categorical"]


def _allow_a_marked_key(schemas: dict[str, Any]) -> None:
    _properties(schemas["latest"], "$.semantic_models[].measures[]")[0]["type"] = {"type": "string"}


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        pytest.param(_plant_key, "$.models[]: 'x_planted' is allowed by latest, and is on neither list", id="a key on neither list"),
        pytest.param(_drop_kept_key, "$.models[]: the kept key 'columns' is allowed by neither schema", id="a kept key no schema allows"),
        pytest.param(
            _drop_kept_value, "$.semantic_models[].dimensions[].type: the kept value 'categorical' is allowed by neither schema",
            id="a kept value no schema allows",
        ),
        pytest.param(
            _allow_a_marked_key, "$.semantic_models[].measures[]: the kept key 'type' is marked as allowed by neither schema, and a schema allows it",
            id="a marked key a schema allows",
        ),
    ],
)
def test_the_read_side_is_red_on_a_planted_schema(schemas, plant, expected):
    planted = copy.deepcopy(schemas)
    plant(planted)
    assert expected in dbt_spelling.read_side(REGISTRY, planted)


def _relationships(parameters: str) -> Callable[[dict[str, str]], None]:
    def plant(texts: dict[str, str]) -> None:
        pattern = r"(\{%\s*test\s+relationships\s*\()[^)]*(\))"
        texts["dbt-adapters"], count = re.subn(pattern, rf"\g<1>{parameters}\g<2>", texts["dbt-adapters"])
        assert count == 1, "the planted definition was not found to plant into"
    return plant


def _drop_unique(texts: dict[str, str]) -> None:
    texts["dbt-adapters"], count = re.subn(r"\{%\s*test\s+unique\s*\(", "{% test x_unique(", texts["dbt-adapters"])
    assert count == 1, "the planted definition was not found to plant into"


@pytest.mark.parametrize(
    ("plant", "expected"),
    [
        pytest.param(_drop_unique, "the kept test 'unique' is defined in no pinned definition", id="a kept test undefined"),
        pytest.param(
            _relationships("model, column_name, to, target_field"),
            "relationships: the input 'field' is read and is no parameter of its definition", id="a read input renamed",
        ),
        pytest.param(
            _relationships("model, column_name, to, field, severity"),
            "relationships: the parameter 'severity' is on neither list", id="a parameter on neither list",
        ),
    ],
)
def test_the_input_comparison_is_red_on_a_planted_definition(definitions, plant, expected):
    planted = dict(definitions)
    plant(planted)
    assert expected in dbt_spelling.inputs(REGISTRY, _definitions(planted))


# --- The newest, read by the daily run (#257) -----------------------------------

SHA = "0123456789abcdef0123456789abcdef01234567"


def _pin(name: str) -> dict[str, Any]:
    return dict(next(pin for pin in REGISTRY["pins"] if pin["name"] == name))


def _release(*files: str) -> bytes:
    return json.dumps({"info": {"version": "9.9.9"}, "urls": [
        {"filename": name, "packagetype": "bdist_wheel" if name.endswith(".whl") else "sdist", "url": f"https://f/{name}"}
        for name in files
    ]}).encode()


def _refused_host(url: Any) -> bytes:
    raise OSError("HTTP Error 503")


@pytest.mark.parametrize(
    ("name", "answer"),
    [
        pytest.param("latest", _refused_host, id="a host refusing"),
        pytest.param("dbt-adapters", lambda url: b"<html>", id="an answer that is not the release's JSON"),
        pytest.param("dbt-adapters", lambda url: _release("other-1.0.whl"), id="a release without the file"),
    ],
)
def test_a_fetch_that_fails_raises_fetch_failed_naming_the_pin(monkeypatch, name, answer):
    """The name the filer keys a fetch failure on, apart from a check's red,
    with the pin and the revision it reads out of the message."""

    monkeypatch.setattr(dbt_spelling, "_FAILED", {})
    monkeypatch.setattr(dbt_spelling, "fetch_url", answer)
    with pytest.raises(dbt_spelling.FetchFailed, match=rf"^pin '{name}': \S+ \S+ at {_pin(name)['revision']}: "):
        dbt_spelling.fetch(_pin(name))


def test_a_fetch_that_failed_is_raised_again_and_not_tried_again(monkeypatch):
    """A hanging host costs one pin's attempts, not those once per test that
    reads it (#278's cold review, finding 1)."""

    monkeypatch.setattr(dbt_spelling, "_FAILED", {})
    tried: list[str] = []
    monkeypatch.setattr(dbt_spelling, "fetch_url", lambda url: tried.append(url) or _refused_host(url))
    for _ in range(2):
        with pytest.raises(dbt_spelling.FetchFailed, match="HTTP Error 503"):
            dbt_spelling.fetch(_pin("latest"))
    assert len(tried) == 1


@pytest.mark.parametrize(
    ("name", "data"),
    [
        pytest.param("dbt-adapters", _release("x.whl"), id="an archive without its member"),
        pytest.param("latest", b"<html>", id="a schema that is not JSON"),
    ],
)
def test_a_file_that_arrives_and_cannot_be_read_raises_fetch_failed(name, data):
    """#278's cold review, finding 2: dbt moving a member out of its wheel
    is one red naming the pin, not one per test the fixture stops."""

    with pytest.raises(dbt_spelling.FetchFailed, match=rf"^pin '{name}': "):
        dbt_spelling.member_text(_pin(name), data)


def test_published_reads_each_pin_where_the_newest_file_says_unchecked(monkeypatch, tmp_path):
    revisions = tmp_path / "revisions.json"
    revisions.write_text(json.dumps({"latest": {"revision": SHA}, "dbt-adapters": {"revision": "9.9.9", "path": "x-9.9.9.whl"}}), encoding="utf-8")
    monkeypatch.setenv(dbt_spelling.NEWEST, str(revisions))
    fetched: list[tuple[str, str]] = []
    monkeypatch.setattr(dbt_spelling, "fetch", lambda pin: fetched.append((pin["revision"], pin["path"])) or b"{}")
    monkeypatch.setattr(dbt_spelling, "member_text", lambda pin, data: data.decode())
    assert dbt_spelling.published([_pin("latest"), _pin("dbt-adapters")]) == {"latest": "{}", "dbt-adapters": "{}"}
    assert fetched == [(SHA, _pin("latest")["path"]), ("9.9.9", "x-9.9.9.whl")]
    with pytest.raises(LookupError, match="no revision for the pin 'dbt-utils'"):
        dbt_spelling.published([_pin("dbt-utils")])


def _resolver(monkeypatch: pytest.MonkeyPatch, git: dict[str, str], release: str = "1.5.0") -> list[list[str]]:
    """`git ls-remote` answering from `git` (ref -> sha), `gh` naming
    `release`, PyPI one wheel; each call, and each URL read, is recorded."""

    calls: list[list[str]] = []

    def run(*argv: str) -> str:
        calls.append(list(argv))
        if argv[0] == "gh":
            return f"{release}\n"
        return "".join(f"{git[ref]}\t{ref}\n" for ref in argv[3:] if ref in git)

    def fetch_url(url: str) -> bytes:
        calls.append(["url", url])
        return _release("dbt_adapters-9.9.9-py3-none-any.whl", "dbt_adapters-9.9.9.tar.gz")

    monkeypatch.setattr(dbt_spelling, "_run", run)
    monkeypatch.setattr(dbt_spelling, "fetch_url", fetch_url)
    return calls


def test_the_newest_of_each_pin_is_resolved_as_its_newest_field_says(monkeypatch):
    """`head` is the default branch's head, read once for both schemas;
    `release` is the latest release, on GitHub or PyPI; a ref given in its
    place is read instead, and an empty one is none."""

    calls = _resolver(monkeypatch, {"HEAD": SHA, "refs/tags/1.5.0": "b" * 40, "refs/tags/1.3.0": "c" * 40})
    found = dbt_spelling.newest(REGISTRY["pins"], {"dbt-labs/dbt-jsonschema": ""})
    assert {name: found[name]["revision"] for name in found} == {
        "latest": SHA, "latest_fusion": SHA, "dbt-utils": "1.5.0", "dbt-adapters": "9.9.9",
    }
    assert found["dbt-adapters"]["path"] == "dbt_adapters-9.9.9-py3-none-any.whl"
    assert found["latest"]["pinned"] == _pin("latest")["revision"]
    assert sum(call[:2] == ["git", "ls-remote"] and "HEAD" in call for call in calls) == 1
    assert ["url", "https://pypi.org/pypi/dbt-adapters/json"] in calls


def test_a_ref_given_is_read_in_place_of_the_newest(monkeypatch):
    """A full sha as written; a tag peeled to its commit; a release tag
    checked to exist; a PyPI release by its version."""

    other = "d" * 40
    calls = _resolver(monkeypatch, {"refs/tags/v2": "e" * 40, "refs/tags/v2^{}": other, "refs/tags/1.3.0": "c" * 40})
    at = {"dbt-labs/dbt-jsonschema": SHA, "dbt-labs/dbt-utils": "1.3.0", "dbt-adapters": "1.2.3"}
    found = dbt_spelling.newest([_pin("latest"), _pin("dbt-utils"), _pin("dbt-adapters")], at)
    assert [found[name]["revision"] for name in ("latest", "dbt-utils", "dbt-adapters")] == [SHA, "1.3.0", "9.9.9"]
    assert ["url", "https://pypi.org/pypi/dbt-adapters/1.2.3/json"] in calls
    assert not any(call[:1] == ["gh"] for call in calls)
    assert dbt_spelling.newest([_pin("latest")], {"dbt-labs/dbt-jsonschema": "v2"})["latest"]["revision"] == other


@pytest.mark.parametrize(
    ("pin", "at", "release", "expected"),
    [
        pytest.param("dbt-utils", "0.0.0", "1.5.0", "has no branch or tag named '0.0.0'", id="a ref that names nothing"),
        pytest.param("dbt-utils", "", "", "answered no latest release", id="no latest release"),
    ],
)
def test_the_resolver_refuses_what_it_cannot_find(monkeypatch, pin, at, release, expected):
    _resolver(monkeypatch, {}, release)
    with pytest.raises(LookupError, match=expected):
        dbt_spelling.newest([_pin(pin)], {str(_pin(pin)["repository"]): at})


def test_the_resolver_refuses_a_release_without_exactly_one_wheel(monkeypatch):
    _resolver(monkeypatch, {})
    monkeypatch.setattr(dbt_spelling, "fetch_url", lambda url: _release("dbt_adapters-9.9.9.tar.gz"))
    with pytest.raises(LookupError, match="publishes 0 wheels, not one"):
        dbt_spelling.newest([_pin("dbt-adapters")], {})


#: Every tracked file that writes `NEWEST`'s name, a name one file sets and
#: another reads (#249, ruling 1.3). The workflows that set it are the daily
#: run against the newest and the run against exmergo/dex's `main` on a
#: dispatch that forces a fetch to fail; no other reads dbt unchecked, so a
#: pull request's run never does. `AGENTS.md` sets it in its reproduction
#: command, and the rest name it. Counted rather than written again, so a
#: rename in one file is red against every other.
WRITES_NEWEST = {
    ".github/workflows/dbt-newest.yml", ".github/workflows/upstream-main.yml",
    "AGENTS.md", "docs/design/verification.md", "scripts/dbt_spelling.py",
}


def test_every_file_that_names_the_newest_names_it_as_this_module_does():
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert "scripts/dbt_spelling.py" in tracked, "git listed no tracked file"
    writing = {name for name in tracked if dbt_spelling.NEWEST in _text(REPO_ROOT / name)}
    assert writing == WRITES_NEWEST


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
