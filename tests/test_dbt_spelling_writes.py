# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""What this package writes in dbt's spelling, validated against dbt's published schemas.

#256 builds the write side of #250's check (rulings 1.2, 5.2 and 6.2). This
package writes dbt's spelling in three places, and each is validated against
both schemas `registries/dbt-spelling.yml` pins, `latest` and `latest_fusion`,
fetched at their revisions and checked against their sha256 first:

- **the conformance builders' output**, here: every builder in
  `dagster_dex.conformance.__all__`, called with each combination of its
  keyword-only flags, so a builder or a flag added later is validated with
  no change to this file;
- **the examples' YAML**, here: every module-level constant in `examples/`
  named `*_YML`, and every dict whose keys name `.yml` or `.yaml` files, read
  out of each example's source with `ast`, so no example is imported and
  this runs with neither the orchestrator nor the engine;
- **the edits `write_edits` writes**, in `tests/test_dex_bridge.py`, which
  needs the engine: every file its write-tier tests write is validated there.

A refusal is red unless an entry of the file's `exempt` list covers it
(`scripts/dbt_spelling.py` says how), and an exemption that covers nothing
written is red too.

**Not validated, and why:** `malformed_yaml()` is unparseable on purpose, and
the whole loop's `CONFIG_YML` is dex's configuration, not a dbt file (#256,
comment 7560744651). Each is named below, and a name that stops matching a
write is red, so the list cannot outlive what it excludes. Nor is YAML an
example derives at run time from a constant here, such as the whole loop's
leg-12 redefinition of a measure.

**It needs the network**, for the pinned schemas, and runs wherever the suite
runs, `suite` among them, so the `tests` gate requires it (#250, ruling 7.4).
The validator is `jsonschema`, a floor in the `test` extra (#250, decision 8).
"""

from __future__ import annotations

import ast
import copy
import dataclasses
import importlib.util
import inspect
import itertools
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from dagster_dex import conformance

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

REGISTRY = loader.load(loader.REGISTRIES / "dbt-spelling.yml")
EXEMPT = REGISTRY["exempt"]

#: What this package writes that is not in dbt's spelling, and so is not
#: validated, each with its reason.
NOT_DBT = {
    "conformance.malformed_yaml()": "input that does not parse, on purpose",
    "examples/walk_the_whole_loop.py CONFIG_YML": "dex's configuration, not a dbt file",
}


# --- What is written -------------------------------------------------------------

def _calls(builder: Callable[..., str]) -> list[dict[str, bool]]:
    """Each combination of the builder's keyword-only flags, all off first."""

    flags = [p for p in inspect.signature(builder).parameters.values() if p.kind is p.KEYWORD_ONLY]
    assert all(p.default is False for p in flags), f"{builder.__name__} has a keyword-only argument that is no flag"
    return [dict(zip([p.name for p in flags], combo)) for combo in itertools.product((False, True), repeat=len(flags))]


def _label(name: str, call: dict[str, bool]) -> str:
    return f"conformance.{name}({', '.join(f'{flag}=True' for flag, on in call.items() if on)})"


def builders_write() -> dict[str, str]:
    """What each builder writes, by a label naming the call."""

    written: dict[str, str] = {}
    for name in conformance.__all__:
        builder = getattr(conformance, name)
        if inspect.isfunction(builder):
            written.update({_label(name, call): builder(**call) for call in _calls(builder)})
    return written


def _yaml_files(node: ast.Dict) -> bool:
    return bool(node.keys) and all(
        isinstance(key, ast.Constant) and str(key.value).endswith((".yml", ".yaml")) for key in node.keys
    )


def examples_write() -> dict[str, str]:
    """The YAML each example holds, by a label naming the example and the constant."""

    written: dict[str, str] = {}
    for path in sorted((REPO_ROOT / "examples").glob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
                continue
            label = f"examples/{path.name} {node.targets[0].id}"
            if node.targets[0].id.endswith("_YML"):
                written[label] = ast.literal_eval(node.value)
            elif isinstance(node.value, ast.Dict) and _yaml_files(node.value):
                written.update({f"{label}[{key}]": text for key, text in ast.literal_eval(node.value).items()})
    return written


WRITTEN = {**builders_write(), **examples_write()}


def test_every_example_and_builder_is_read_and_each_exclusion_names_a_write():
    """The positive control: an empty read would pass the check below, so
    each example and each builder must contribute a write, and an exclusion
    that names nothing would hide its successor."""

    examples = {path.name for path in (REPO_ROOT / "examples").glob("*.py")}
    assert examples and examples == {label.split()[0].removeprefix("examples/") for label in WRITTEN if label.startswith("examples/")}
    builders = {name for name in conformance.__all__ if inspect.isfunction(getattr(conformance, name))}
    assert builders and builders == {label.split("(")[0].removeprefix("conformance.") for label in WRITTEN if label.startswith("conformance.")}
    assert set(NOT_DBT) <= set(WRITTEN), sorted(set(NOT_DBT) - set(WRITTEN))


# --- The check -----------------------------------------------------------------

@pytest.fixture(scope="module")
def schemas() -> dict[str, Any]:
    pins = [pin for pin in REGISTRY["pins"] if pin["holds"] == "schema"]
    return {name: json.loads(text) for name, text in dbt_spelling.published(pins).items()}


def _refusals(written: dict[str, str], schemas: dict[str, Any]) -> list[Any]:
    return [
        refusal
        for label, text in written.items()
        if label not in NOT_DBT
        for refusal in dbt_spelling.refusals(label, yaml.safe_load(text), schemas)
    ]


@pytest.fixture(scope="module")
def found(schemas: dict[str, Any]) -> list[Any]:
    return _refusals(WRITTEN, schemas)


def test_what_this_package_writes_validates_against_both_schemas(found):
    findings = dbt_spelling.unexempted(found, EXEMPT)
    assert findings == [], dbt_spelling.report(findings)


def test_every_exemption_covers_a_refusal_of_what_is_written(found):
    findings = dbt_spelling.unused(found, EXEMPT)
    assert findings == [], dbt_spelling.report(findings)


# --- Calibration: each arm fires on a planted write ------------------------------

def _document(label: str) -> Any:
    return yaml.safe_load(WRITTEN[label])


def _with(label: str, change: Callable[[Any], None]) -> str:
    document = _document(label)
    change(document)
    return yaml.safe_dump(document, sort_keys=False)


def _bogus_input(document: Any) -> None:
    document["models"][0]["columns"][0]["tests"][0]["relationships"]["bogus"] = 1


def _a_second_defect_beside_it(document: Any) -> None:
    document["models"][0]["columns"][0]["tests"][0]["bogus"] = 1


def _metric_as_text(document: Any) -> None:
    document["metrics"][0] = "daily_revenue"


def _composite_on_a_column(document: Any) -> None:
    document["models"][0]["columns"] = [{"name": "date", "tests": document["models"][0].pop("tests")}]


#: Each planted write, under the label it is validated as, and the refusal
#: that must stay red. Each is outside the exemption by one clause.
PLANTED = [
    pytest.param(
        "conformance.a_source_declaration()", _with("conformance.a_source_declaration()", lambda d: d["sources"][0].update(tables="orders")),
        "conformance.a_source_declaration() against latest", id="a write a schema refuses",
    ),
    pytest.param(
        "conformance.a_join_declaration()", _with("conformance.a_join_declaration()", _bogus_input),
        "unexpected 'bogus'", id="a property the exemption does not name",
    ),
    pytest.param(
        "conformance.a_join_declaration()", _with("conformance.a_join_declaration()", _a_second_defect_beside_it),
        "unnamed 'type at $.models[0].columns[0].tests[0].bogus'", id="a defect beside an exempted one",
    ),
    pytest.param(
        "conformance.a_join_declaration(arguments=True)", WRITTEN["conformance.a_join_declaration()"],
        "conformance.a_join_declaration(arguments=True) against latest_fusion", id="a write the exemption does not name",
    ),
    pytest.param(
        "conformance.a_composite_key_declaration()", _with("conformance.a_composite_key_declaration()", _composite_on_a_column),
        "$.models[0].columns[0].tests[0]", id="a place the exemption does not name",
    ),
    pytest.param(
        "conformance.a_semantic_definition()", _with("conformance.a_semantic_definition()", _metric_as_text),
        "(no property)", id="a refusal that names no property",
    ),
    # A regression case: `9a08769` held this text as the whole loop's
    # `SEMANTICS_YML`, which `latest` refuses and no exemption covers (#256,
    # comment 7560744651).
    pytest.param(
        "examples/walk_the_whole_loop.py SEMANTICS_YML",
        "semantic_models:\n  - name: sales\n    model: ref('fact_sales')\n    dimensions:\n      - name: date_key\n"
        "        expr: date_key\n    measures:\n      - name: amount\n        expr: amount\n"
        "metrics:\n  - name: total_amount\n    type: simple\n    type_params:\n      measure: amount\n",
        "missing 'label'", id="the walk's semantics as they were",
    ),
]


@pytest.mark.parametrize(("label", "text", "expected"), PLANTED)
def test_a_planted_write_outside_the_exemption_is_red(schemas, label, text, expected):
    findings = dbt_spelling.unexempted(_refusals({label: text}, schemas), EXEMPT)
    assert any(expected in finding for finding in findings), findings


def test_an_exempted_refusal_against_the_other_schema_is_red(found):
    """No pinned schema refuses the builders' flat inputs but `latest_fusion`,
    so the refusal is moved to `latest` by hand."""

    flat = [r for r in found if r.write == "conformance.a_join_declaration()" and r.schema == "latest_fusion"]
    assert flat and dbt_spelling.unexempted(flat, EXEMPT) == []
    moved = [dataclasses.replace(r, schema="latest") for r in flat]
    assert dbt_spelling.unexempted(moved, EXEMPT) == [str(r) for r in moved]


@pytest.mark.parametrize(
    ("field", "value", "what"),
    [
        pytest.param("writes", "conformance.a_source_declaration()", "write", id="a write"),
        pytest.param("places", "$.models[]", "place", id="a place"),
        pytest.param("properties", "relationships", "property", id="a property"),
    ],
)
def test_an_exemption_listing_what_nothing_written_needs_is_red(found, field, value, what):
    exempt = copy.deepcopy(EXEMPT)
    exempt[1][field].append(value)
    assert dbt_spelling.unused(found, exempt) == [f"exempt[1] lists the {what} {value!r}, and no refusal it covers has it"]
