# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The boundary with dex-core, exercised against the real package.

Skipped wholesale when dex-core is absent, which is the property worth having:
everything else in this package must pass without it. If these were not
skippable, the "engine-free core" claim would be untestable.
"""

from __future__ import annotations

import ast
import collections
import functools
import importlib.util
import json
import pathlib
import re
import sys
from typing import NamedTuple

import pytest
import yaml

from dagster_dex import DagsterProject, ProjectModel
from dagster_dex.conformance import (
    a_composite_key_declaration,
    a_join_declaration,
    a_semantic_definition,
    a_semantic_definition_with_a_duplicate_field,
    a_semantic_definition_without_expr,
    a_single_key_declaration,
    a_source_declaration,
    malformed_yaml,
)
from dagster_dex.declarations import _key_identity, parse_declarations
from dagster_dex.model import DeclaredKey

pytest.importorskip("exmergo_dex_core", reason="the [dex] extra is not installed")

from dagster_dex.dex import (  # noqa: E402
    DexProject,
    ProjectContext,
    project_from_context,
    semantic_layer_notes,
    to_project_definitions,
    to_semantic_layer,
    to_transform_layer,
    transform_layer_notes,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# --- Every edit `write_edits` writes here, validated (#256) ---------------------
#
# The third thing this package writes in dbt's spelling is the edits
# `write_edits` writes (#250, ruling 5.2), "as this file's write-tier tests
# produce them". So every file `write_edits` writes while a test here runs is
# recorded, and validated at the test's teardown against both schemas
# `registries/dbt-spelling.yml` pins. A refusal is red with no exemption: none
# is ruled for an edit, and a red here is put to the owner (#250, ruling 3.2).
# `tests/test_dbt_spelling_writes.py` holds the other two things written. The
# schemas are fetched once, at the first write, at their pins, or at the newest
# where `.github/workflows/dbt-newest.yml` says so (#257).

_loader = _load_script("load_registry")
_dbt_spelling = _load_script("dbt_spelling")


@functools.cache
def _schemas() -> dict:
    registry = _loader.load(_loader.REGISTRIES / "dbt-spelling.yml")
    pins = [pin for pin in registry["pins"] if pin["holds"] == "schema"]
    return {name: json.loads(text) for name, text in _dbt_spelling.published(pins).items()}


def _refused(written: list[tuple[str, str]]) -> list[str]:
    """What either schema refuses in the files `write_edits` wrote."""

    return [
        str(refusal)
        for path, content in written
        for refusal in _dbt_spelling.refusals(f"write_edits {path}", yaml.safe_load(content), _schemas())
    ]


@pytest.fixture(autouse=True)
def edits_written(monkeypatch):
    """Each `(path, content)` `write_edits` writes during the test, validated
    once it ends. A delete writes no content, and is not recorded."""

    from dagster_dex.dex import EditableDexProject

    written: list[tuple[str, str]] = []
    original = EditableDexProject.write_edits

    def recording(self, edits, *args, **kwargs):
        result = original(self, edits, *args, **kwargs)
        written.extend(
            (edit.path, edit.new_content)
            for edit in edits
            if edit.path in result.written and edit.new_content is not None
        )
        return result

    monkeypatch.setattr(EditableDexProject, "write_edits", recording)
    yield written
    refused = _refused(written)
    assert refused == [], _dbt_spelling.report(refused)


MODELS = (
    ProjectModel(name="dim_date", layer="silver"),
    ProjectModel(name="fact_orders", depends_on=("dim_date",), layer="gold"),
    ProjectModel(name="fact_sessions", depends_on=("dim_date",), layer="gold"),
)


def a_project(**sources) -> DagsterProject:
    return DagsterProject(
        MODELS,
        name="demo_project",
        declaration_sources=sources.get("declarations", {}),
        semantic_sources=sources.get("semantics", {}),
        source_declarations=sources.get("source_declarations", {}),
    )


class TestTheMappingIsLossless:
    def test_a_single_column_key_becomes_a_declared_key(self):
        defs = to_project_definitions(
            a_project(declarations={"d": a_single_key_declaration()}).declarations()
        )
        assert [(k.model, k.column) for k in defs.declared_keys] == [("dim_date", "date")]
        assert defs.declared_composite_keys == []

    def test_a_composite_key_becomes_a_composite_key_at_full_width(self):
        """The split this asserts is the interesting half: one tuple on our
        side becomes one of two different types on theirs, chosen by width."""

        defs = to_project_definitions(
            a_project(declarations={"f": a_composite_key_declaration()}).declarations()
        )
        assert defs.declared_keys == []
        assert len(defs.declared_composite_keys) == 1
        assert defs.declared_composite_keys[0].columns == [
            "date",
            "provider",
            "product_id",
            "order_type",
        ]

    def test_a_join_becomes_a_foreign_key(self):
        defs = to_project_definitions(
            a_project(declarations={"j": a_join_declaration()}).declarations()
        )
        assert len(defs.foreign_keys) == 1
        fk = defs.foreign_keys[0]
        assert (fk.model, fk.column, fk.to_model, fk.to_column) == (
            "fact_sessions",
            "date",
            "dim_date",
            "date",
        )

    def test_a_foreign_key_keeps_its_two_columns_apart(self):
        """The case above is `date` on both ends, so it cannot distinguish
        `to_column` from a mirror of `column`. This one can, and it is the arm
        that matters: `fk.to_column` is what dex resolves against the target
        relation, so a mirrored value names a column the target may not have.

        Asserted here as well as in `conformance.py` on purpose. The contract
        proves the neutral model keeps the two apart; this proves they survive
        translation into dex-core's own `DeclaredForeignKey`, which is a
        separate mapping and could drop one side on its own.
        """

        defs = to_project_definitions(
            a_project(
                declarations={
                    "j": a_join_declaration(
                        from_model="fact_pageviews",
                        from_column="product_url",
                        to_model="dim_product",
                        to_column="canonical_url",
                    )
                }
            ).declarations()
        )
        assert len(defs.foreign_keys) == 1
        fk = defs.foreign_keys[0]
        assert (fk.model, fk.column, fk.to_model, fk.to_column) == (
            "fact_pageviews",
            "product_url",
            "dim_product",
            "canonical_url",
        )
        assert fk.column != fk.to_column

    def test_the_result_is_dex_cores_own_type(self):
        from exmergo_dex_core.dbt_project import ProjectDefinitions

        defs = to_project_definitions(a_project().declarations())
        assert isinstance(defs, ProjectDefinitions)


class TestWhatDoesNotSurvive:
    def test_not_applicable_freshness_arrives_as_false_and_is_noted(self):
        """`manifest_stale=False` on the far side reads as 'current'. It is
        not: there is no manifest at all. The note is the only place that
        distinction survives the crossing."""

        defs = to_project_definitions(a_project().declarations())
        assert defs.manifest_stale is False
        assert any("not applicable" in n for n in defs.notes)

    def test_an_empty_project_is_not_present(self):
        defs = to_project_definitions(
            DagsterProject((), name="demo_project").declarations()
        )
        assert defs.present is False

    def test_a_project_with_models_is_present(self):
        """Guards the assertion above from passing for the wrong reason."""

        assert to_project_definitions(a_project().declarations()).present is True


class TestTheTransformLayerBridge:
    """Tier 2, the Maintain channel."""

    def test_the_result_is_dex_cores_own_type(self):
        from exmergo_dex_core.maintain.snapshot import TransformLayer

        layer = to_transform_layer(a_project().declarations())
        assert isinstance(layer, TransformLayer)

    def test_it_is_accepted_into_dex_cores_own_snapshot(self):
        """The assertion that is more than a type check: the engine's baseline
        document validates what we produced. A shape that satisfies our tests
        and not their model would fail here and nowhere else."""

        from exmergo_dex_core.maintain.snapshot import Snapshot

        snapshot = Snapshot(
            created_at="2026-08-02T00:00:00Z",
            transform_layer=to_transform_layer(
                a_project(source_declarations={"dim_date": a_source_declaration()}).declarations()
            ),
        )
        assert snapshot.transform_layer is not None
        assert snapshot.transform_layer.sources[0].table == (
            "orders_export_v1"
        )

    def test_a_source_crosses_with_its_system_schema_and_columns(self):
        layer = to_transform_layer(
            a_project(source_declarations={"dim_date": a_source_declaration()}).declarations()
        )
        assert len(layer.sources) == 1
        source = layer.sources[0]
        assert source.source_name == "sales"
        assert source.schema_name == "sales"
        assert source.columns == ["placed_at", "amount"]

    def test_model_sources_names_the_reader_and_the_qualified_table(self):
        """This mapping is how a warehouse finding is traced to the models it
        lands on. Getting it empty is what gives a warehouse finding a permanently
        empty blast radius, and an empty blast radius looks exactly like an isolated
        table."""

        layer = to_transform_layer(
            a_project(
                source_declarations={"fact_orders": a_source_declaration()}
            ).declarations()
        )
        assert layer.model_sources == {
            "fact_orders": ["sales.orders_export_v1"]
        }

    def test_model_refs_names_only_models_this_project_builds(self):
        layer = to_transform_layer(a_project().declarations())
        assert layer.model_refs == {
            "fact_sessions": ["dim_date"],
            "fact_orders": ["dim_date"],
        }

    def test_files_is_empty_because_there_are_none(self):
        assert to_transform_layer(a_project().declarations()).files == {}


class TestWhatTierTwoCannotCarry:
    """What the tier-2 mapping still loses, asserted rather than described.

    Gap D closed upstream in 1.6.0 (`exmergo/dex#193`): `path` became optional
    and both layers gained `notes`. The two assertions that encoded its absence
    are now inverted rather than deleted, because the thing worth guarding did
    not go away - it moved from "we disclose the sentinel" to "we do not
    reintroduce one".
    """

    def test_a_source_path_is_none_rather_than_invented(self):
        """`SourceTable.path` is `str | None` since 1.6.0 and this format has no
        path to give. `None` reads as 'no provenance'; a synthesized one would be
        shown to an analyst as the evidence for a high-severity finding."""

        layer = to_transform_layer(
            a_project(source_declarations={"dim_date": a_source_declaration()}).declarations()
        )
        assert layer.sources[0].path is None

    def test_no_source_carries_the_retired_empty_string_sentinel(self):
        """The regression arm. `""` validated fine while the field was required
        and would validate fine now, so nothing but this fails if someone
        restores it - and `dangling_source` would go back to showing a blank
        `declared_in` instead of omitting the key."""

        layer = to_transform_layer(
            a_project(source_declarations={"dim_date": a_source_declaration()}).declarations()
        )
        assert all(source.path != "" for source in layer.sources)

    def test_the_disclosure_now_has_a_home_on_the_engines_own_type(self):
        """The inverse of what this asserted before 1.6.0. Binding the layer's
        `notes` to the function rather than re-asserting the text is the point:
        the two cannot drift apart, and a note added to one arrives in both."""

        declarations = a_project().declarations()
        layer = to_transform_layer(declarations)
        assert layer.notes == list(transform_layer_notes(declarations))
        assert layer.notes, "a project with models always discloses absent file hashes"

    def test_an_empty_projects_layer_says_nothing(self):
        """The quiet arm, paired with the loud one above. A `notes` field that is
        populated unconditionally carries no information, and equality against
        the function would hide that by moving in lockstep."""

        layer = to_transform_layer(DagsterProject((), name="c").declarations())
        assert layer.notes == []

    def test_absent_file_hashes_are_stated_not_left_to_look_like_no_drift(self):
        notes = transform_layer_notes(a_project().declarations())
        assert any("file hashes are absent" in n for n in notes)

    def test_a_dependency_on_neither_a_model_nor_a_source_is_reported(self):
        """It is dropped from `model_refs`, which is correct and silent. The
        note is the part that keeps it from being invisible."""

        project = DagsterProject(
            (ProjectModel(name="fact_x", depends_on=("vanished",)),), name="demo_project"
        )
        assert "vanished" in " ".join(transform_layer_notes(project.declarations()))


class TestTheSemanticLayerMapping:
    """`to_semantic_layer`, the second half of tier 2."""

    def test_a_well_formed_declaration_maps_every_channel(self):
        layer = to_semantic_layer(
            a_project(semantics={"s": a_semantic_definition()}).declarations()
        )
        model = layer.semantic_models[0]

        assert model.name == "mart_revenue"
        assert model.model_ref == "mart_revenue"
        assert model.dimensions == {"date": "date", "provider": "provider"}
        assert model.measures == {"daily_revenue_net": "daily_revenue_net"}
        assert model.content_sha256, "the engine keys definition drift on this"

    def test_only_the_categorical_dimension_reaches_the_categorical_channel(self):
        """`categorical_dimensions` requires `str` values, so an unresolved field is
        absent from it rather than present as `None` - being absent is what stops it
        reading as a mapping to nothing."""

        layer = to_semantic_layer(
            a_project(semantics={"s": a_semantic_definition()}).declarations()
        )

        assert layer.semantic_models[0].categorical_dimensions == {"provider": "provider"}

    def test_a_metric_carries_the_measure_it_is_computed_from(self):
        layer = to_semantic_layer(
            a_project(semantics={"s": a_semantic_definition()}).declarations()
        )

        assert [m.name for m in layer.metrics] == ["daily_revenue"]
        assert layer.metrics[0].input_measures == ["daily_revenue_net"]

    def test_an_unresolvable_field_arrives_as_none_and_is_disclosed(self):
        """The two halves have to travel together.

        `None` in the layer is what stops dex-core resolving a fabricated column;
        the note is what stops a human reading the resulting silence as agreement.
        Neither alone is honest, and since 1.6.0 `SemanticLayer` has room for
        both - `notes` arrived with `exmergo/dex#193`, so the two halves now
        travel in one object instead of needing a caller to pair them.
        """

        declarations = a_project(
            semantics={"s": a_semantic_definition_without_expr()}
        ).declarations()
        layer = to_semantic_layer(declarations)
        notes = semantic_layer_notes(declarations)

        assert layer.semantic_models[0].measures == {"revenue_with_fee": None}
        assert any("no warehouse column" in note for note in notes)
        assert layer.notes == list(notes), "the pairing is the layer's job now, not the caller's"

    def test_a_project_declaring_no_semantics_produces_a_silent_layer(self):
        """The quiet arm for the semantic half.

        Added after a mutation run: deleting `notes=` from `to_semantic_layer`
        left all 91 tests green, because every semantic assertion read the
        standalone function rather than the layer. The loud arm above and this
        one together are what make the field load-bearing.
        """

        declarations = DagsterProject((), name="c").declarations()
        layer = to_semantic_layer(declarations)

        assert layer.notes == []
        assert semantic_layer_notes(declarations) == ()

    def test_a_categorical_dimension_with_no_column_is_dropped_not_passed_as_none(self):
        """The one field whose unresolved state would reach a **required** value.

        `dimensions` is `dict[str, str | None]`, so an unresolved field rides along
        as `None`. `categorical_dimensions` is `dict[str, str]`, so the same field
        cannot: passing it would be rejected outright by the engine's own model, and
        `semantic_layer()` would raise on a declaration that is perfectly legal.

        This is the assertion the first version of this suite lacked. It read
        `categorical_dimensions == {}` against a fixture with **no categorical
        dimension in it**, so it passed because the set was empty rather than because
        anything was dropped - and deleting the `f.column is not None` guard left all
        84 tests green. `region` exists in the fixture specifically to close that.
        """

        declarations = a_project(
            semantics={"s": a_semantic_definition_without_expr()}
        ).declarations()

        layer = to_semantic_layer(declarations)
        model = layer.semantic_models[0]

        # Present in the nullable channel...
        assert model.dimensions["region"] is None
        # ...and absent from the one that requires a real column.
        assert "region" not in model.categorical_dimensions
        assert model.categorical_dimensions == {}

    def test_a_redeclared_field_reaches_the_engine_once_and_deterministically(self):
        """The dict conversion assumes unique names; the parser now guarantees it.

        Without the parser-side guarantee this mapping keeps whichever duplicate came
        last, which is a coin flip dressed as a rule.

        **The disclosure is on `declarations.notes`, not `semantic_layer_notes()`,
        and the split is deliberate.** A duplicate is dropped while *reading the
        declaration*, so it belongs to the declaration channel - which reaches
        `ProjectDefinitions.notes`, a field the engine actually has.
        `semantic_layer_notes()` exists only for losses that happen in the *mapping*,
        because `SemanticLayer` has nowhere to put them. Reporting this in both would
        double-report one drop.
        """

        declarations = a_project(
            semantics={"s": a_semantic_definition_with_a_duplicate_field()}
        ).declarations()

        layer = to_semantic_layer(declarations)

        assert layer.semantic_models[0].measures == {"total": "total_a"}
        assert any("redeclare" in note for note in declarations.notes)
        assert not any("redeclare" in note for note in semantic_layer_notes(declarations))

    def test_a_project_with_no_semantics_produces_an_empty_layer_and_no_notes(self):
        declarations = a_project().declarations()

        layer = to_semantic_layer(declarations)

        assert layer.semantic_models == [] and layer.metrics == []
        assert semantic_layer_notes(declarations) == ()

    def test_the_layer_validates_inside_the_engines_own_snapshot(self):
        """Feeding ours into dex-core's `Snapshot` beats any assertion about shape:
        it is the type the engine will actually hold."""

        from exmergo_dex_core.maintain.snapshot import Snapshot

        declarations = a_project(semantics={"s": a_semantic_definition()}).declarations()

        snapshot = Snapshot(
            created_at="2026-08-04T00:00:00+00:00",
            transform_layer=to_transform_layer(declarations),
            semantic_layer=to_semantic_layer(declarations),
        )

        assert snapshot.semantic_layer.semantic_models[0].measures["daily_revenue_net"]


ENGINE = "exmergo_dex_core"


def engine_imports(source: str) -> tuple[list[str], list[str]]:
    """Every `exmergo_dex_core` name `source` imports, and the private ones.

    Both statement forms are read. A plain `import` contributes its dotted
    path (an `as` alias changes the local name, not what is imported); a
    `from` import contributes the module path joined to each imported name.
    So one rule covers a private module, a private name, and either form: a
    name is private when any dotted segment of it starts with `_`.
    """

    def is_engine(module: str) -> bool:
        return module == ENGINE or module.startswith(ENGINE + ".")

    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names if is_engine(alias.name))
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            module = node.module or ""
            if is_engine(module):
                found.extend(f"{module}.{alias.name}" for alias in node.names)
    private = [name for name in found if any(p.startswith("_") for p in name.split("."))]
    return found, private


def inside_a_method(statement: str) -> str:
    """Where the gap was measured: an import a module-level scan would miss."""

    return f"class Bridge:\n    def method(self):\n        {statement}\n"


class TestNoPrivateImports:
    def test_the_boundary_module_imports_nothing_private(self):
        """`exmergo/dex#144`'s acceptance criterion, asserted rather than asserted-to.

        The earlier prototype called `dbt_project._declared_from_yaml` and
        `_semantic_from_yaml`, which passes tests and fails the criterion.
        """

        import dagster_dex.dex as bridge

        found, private = engine_imports(
            pathlib.Path(bridge.__file__).read_text(encoding="utf-8")
        )

        assert found, "expected the bridge to import from exmergo_dex_core"
        assert not private, f"private engine imports: {private}"

    @pytest.mark.parametrize(
        ("statement", "expected"),
        [
            ("import exmergo_dex_core._private", ["exmergo_dex_core._private"]),
            (
                "import exmergo_dex_core._private as engine",
                ["exmergo_dex_core._private"],
            ),
            ("import os, exmergo_dex_core._x", ["exmergo_dex_core._x"]),
            ("from exmergo_dex_core._private import x", ["exmergo_dex_core._private.x"]),
            (
                "from exmergo_dex_core.dbt_project import _declared_from_yaml",
                ["exmergo_dex_core.dbt_project._declared_from_yaml"],
            ),
            # Several names to one statement is the form dex.py uses, so the
            # private one must be read wherever it sits in the list.
            (
                "from exmergo_dex_core.transform.plans import EditKind, _hidden",
                ["exmergo_dex_core.transform.plans._hidden"],
            ),
        ],
    )
    def test_the_checker_refuses_a_private_import(self, statement, expected):
        """The red arm, through the function the real test calls: a private
        engine name in either form, alone or beside other names, planted
        inside a method."""

        _, private = engine_imports(inside_a_method(statement))

        assert private == expected

    @pytest.mark.parametrize(
        "statement",
        [
            "import exmergo_dex_core.transform.plans",
            "from exmergo_dex_core.transform.plans import EditKind",
        ],
    )
    def test_the_checker_passes_a_public_import(self, statement):
        """The clean arm: a public import of either form is found, so the
        pass is a reading rather than an empty walk, and none of it is private."""

        found, private = engine_imports(inside_a_method(statement))

        assert found and not private


class TestProjectContext:
    def test_it_is_constructible_with_nothing(self):
        """A format with no repository must be buildable, which is the entire
        argument for the contract not being `resolve(name)(repo_root)`."""

        assert ProjectContext().repo_root is None

    def test_options_default_is_not_shared_between_instances(self):
        first, second = ProjectContext(), ProjectContext()
        assert first.options == {} and second.options == {}
        assert first.options is not second.options


class TestWhatAnUnmappedMeasureCosts:
    """What dex-core does with a measure that names no physical column.

    This is a test about **dex-core's** behaviour, not ours, and it exists because a
    decision rests on it: `SemanticModelDef` keys each measure to a physical column
    and allows `None`, so a format could satisfy tier 2 by mapping every measure to
    `None`. The question is what that costs, and the answer turned out to decide how
    `semantic_layer()` should be written.

    Measuring it rather than reading `drift.py` is the point. The behaviour is one
    `if column is None` away from changing, and if upstream ever changes it the
    reasoning built on top of this rots with nothing saying so.
    """

    MODEL = "mart_revenue"
    MEASURE = "daily_revenue_net"

    def _findings(self, measures):
        """`semantic_free_drift` against a warehouse that DROPPED the measure's column."""

        from exmergo_dex_core.cache import ColumnProfile, Dataset
        from exmergo_dex_core.maintain.drift import semantic_free_drift
        from exmergo_dex_core.maintain.snapshot import (
            SemanticLayer,
            SemanticModelDef,
            Snapshot,
            TransformLayer,
        )

        # `date` survives; the measure's column does not. A real schema change.
        datasets = [
            Dataset(
                identifier=self.MODEL,
                columns=[ColumnProfile(name="date", data_type="DATE")],
            )
        ]
        semantic = SemanticLayer(
            semantic_models=[
                SemanticModelDef(
                    name=self.MODEL,
                    path="",
                    content_sha256="deadbeef",
                    model_ref=self.MODEL,
                    measures=measures,
                )
            ]
        )
        found = semantic_free_drift(
            TransformLayer(models=[self.MODEL]),
            semantic,
            datasets,
            Snapshot(created_at="2026-08-04T00:00:00+00:00"),
        )
        return [f for f in found if f.code == "dangling_reference"]

    def test_a_measure_mapped_to_its_column_catches_the_column_going_away(self):
        """The control arm. Without it, the assertion below could pass because the
        harness never detects anything, which is a different bug wearing the same
        green."""

        findings = self._findings({self.MEASURE: self.MEASURE})

        assert len(findings) == 1
        assert findings[0].severity == "high"
        assert findings[0].column == self.MEASURE

    def test_a_measure_mapped_to_none_is_skipped_silently(self):
        """The cost, and it is paid per measure.

        Not a fabrication risk: upstream annotates these values `str | None` and
        treats `None` as "cannot be checked here", so this is sanctioned. It is a
        *coverage* loss, and an invisible one, because `SemanticLayer` has no
        `notes` field in which a format could say how much of it went unchecked.
        """

        assert self._findings({self.MEASURE: None}) == []

    def test_our_own_pipeline_now_produces_the_mapped_arm(self):
        """The payoff, and the reason O12 was worth fixing rather than noting.

        The two assertions above are hand-built layers proving what dex-core does
        with a column and without one. This one runs the same check through **our**
        parser and boundary end to end, so it fails if `expr` stops being carried at
        any point between the YAML and `SemanticModelDef`. Before the `expr` fix it
        returned no findings, because every measure arrived as `None`.
        """

        layer = to_semantic_layer(
            a_project(semantics={"s": a_semantic_definition(self.MODEL)}).declarations()
        )
        measures = layer.semantic_models[0].measures

        assert measures == {self.MEASURE: self.MEASURE}, (
            "our pipeline must carry the declared column all the way to the engine's "
            f"model, got {measures}"
        )
        assert len(self._findings(measures)) == 1


# --- the factory: how dex-core actually constructs this format ---------------


class _FactoryKey:
    def __init__(self, name: str) -> None:
        self.path = (name,)


class _FactoryDefinition:
    """The three public attributes `from_asset_graph` reads. No orchestrator."""

    def __init__(self, keys, deps=None, metadata=None) -> None:
        self.keys = keys
        self.asset_deps = deps or {}
        self.metadata_by_key = metadata or {}


#: Module-level so the factory can reach it by dotted path, exactly as it would
#: reach a real code location. The test module is importable under pytest's
#: rootdir insertion, so `f"{__name__}:FACTORY_ASSETS"` is a genuine round trip
#: through `importlib` rather than a stub handed in.
FACTORY_ASSETS = [_FactoryDefinition([_FactoryKey("dim_date")])]


def _context(**options):
    return ProjectContext(options=options)


class TestTheFactory:
    """`project_from_context`, which is what `.dex/config.yml` resolves to."""

    def test_it_builds_a_project_dex_core_will_accept(self):
        """The loud arm. `DexProject` is not decoration here: dex refuses a bare
        `DagsterProject` as "missing name, definitions", because this package
        says `format`/`declarations()` where the seam says `name`/`definitions()`.
        """

        project = project_from_context(_context(assets=f"{__name__}:FACTORY_ASSETS", name="demo_project"))

        assert isinstance(project, DexProject)
        # `name` on the seam is the FORMAT identifier, not the instance name.
        # That ambiguity is exactly why this package calls it `format` internally
        # and why `DexProject` renames it at the boundary - so `name="demo_project"`
        # above names the graph and deliberately does NOT surface here.
        assert project.name == "dagster"

        # ...and `definitions()` returns dex-core's own type, not ours. It has no
        # `models`: that vocabulary is this package's. The model list crosses on
        # the tier-2 channel instead, which is the split the seam is built around.
        from exmergo_dex_core.dbt_project import ProjectDefinitions

        assert isinstance(project.definitions(), ProjectDefinitions)
        assert project.definitions().present is True
        assert project.transform_layer().models == ["dim_date"]

    def test_the_registered_entry_point_names_the_factory_not_the_class(self):
        """The regression guard for the entry-point defect.

        The entry point pointed at `project:DagsterProject` from 0.1.0 until
        dex-core 1.6.0 began resolving this group, and then failed on first
        contact: a `ProjectFactory` is called WITH a `ProjectContext`, so the
        context bound to `models`. Nothing could have caught it, because nothing
        looked the group up -- which is exactly why this asserts the registration
        rather than trusting that installing the package proves it.
        """

        import importlib.metadata as md

        registered = {
            ep.name: ep.value
            for ep in md.entry_points(group="exmergo_dex_core.projects")
        }
        assert registered.get("dagster") == "dagster_dex.dex:project_from_context", (
            "the 'dagster' entry point must name a factory taking a ProjectContext, "
            f"not a class. Registered: {registered!r}"
        )
        # And it must actually resolve to the callable, not merely spell it.
        assert md.EntryPoint("dagster", registered["dagster"], "x").load() is project_from_context

    def test_an_option_it_cannot_honor_is_refused_by_name(self):
        """The arm that makes the option surface trustworthy.

        A typo is the likeliest bad option, and the failure it would otherwise
        cause is silent: `declerations` ignored means a project with no declared
        keys, which is a VALID project reporting nothing -- indistinguishable
        from one that genuinely declares none, and it would widen every grain
        finding dex makes.
        """

        with pytest.raises(ValueError, match="declerations"):
            project_from_context(
                _context(assets=f"{__name__}:FACTORY_ASSETS", declerations="/tmp/x")
            )

    def test_every_known_option_is_accepted(self):
        """The quiet arm, and the reason the loud one means anything.

        A factory that refused every unrecognised key would pass the test above
        while being useless. This pins the accepted set from the outside.
        """

        import dagster_dex.dex as dex_module

        assert dex_module._KNOWN_OPTIONS == {
            "artifact",
            "assets",
            "name",
            "declarations",
            "semantics",
            "sources",
            "relations",
        }

    def test_a_missing_source_option_is_refused(self):
        """There is nothing to discover from a directory: the source of truth is
        code, so either the module or a serialized project has to be named."""

        with pytest.raises(ValueError, match="needs either an 'assets' option"):
            project_from_context(_context())

    def test_an_assets_target_without_a_colon_is_refused(self):
        with pytest.raises(ValueError, match="module:attribute"):
            project_from_context(_context(assets="my_project.definitions.all_assets"))

    def test_an_unimportable_assets_module_is_refused_by_name(self):
        with pytest.raises(ValueError, match="no_such_module_anywhere"):
            project_from_context(_context(assets="no_such_module_anywhere:things"))

    def test_a_missing_attribute_is_refused_by_name(self):
        with pytest.raises(ValueError, match="not_an_attribute"):
            project_from_context(_context(assets=f"{__name__}:not_an_attribute"))

    def test_a_relative_directory_with_no_repo_root_is_refused(self):
        """`ProjectContext.repo_root` is nullable, so a relative path is only
        resolvable sometimes. Refusing beats resolving against the process CWD,
        which is whatever directory dex happened to be invoked from."""

        with pytest.raises(ValueError, match="repo_root"):
            project_from_context(
                _context(assets=f"{__name__}:FACTORY_ASSETS", declarations="some/relative/dir")
            )

    def test_a_directory_that_is_not_one_is_refused(self, tmp_path):
        missing = tmp_path / "nope"
        with pytest.raises(ValueError, match="not a directory"):
            project_from_context(
                _context(assets=f"{__name__}:FACTORY_ASSETS", declarations=str(missing))
            )

    def test_declarations_are_read_from_the_directory(self, tmp_path):
        """The path that actually carries meaning: a declared key reaching the
        project changes what dex checks, so an empty read is not a smaller
        answer, it is a different one."""

        # The package's own fixture helper rather than a hand-rolled string. The
        # declaration format is dbt-shaped, and inventing a plausible-looking one
        # here would exercise the parser against a shape nothing produces - which
        # is how a green test comes to mean nothing.
        (tmp_path / "dim_date.yml").write_text(a_single_key_declaration(), encoding="utf-8")
        project = project_from_context(
            _context(assets=f"{__name__}:FACTORY_ASSETS", declarations=str(tmp_path))
        )
        keys = project.definitions().declared_keys
        assert keys, "the declaration directory was not read"
        assert [(k.model, k.column) for k in keys] == [("dim_date", "date")]

    def test_an_empty_declaration_directory_reads_as_empty(self, tmp_path):
        """The quiet arm for the pair above. Without it, the assertion that a
        declaration arrives is equally consistent with declarations arriving
        unconditionally from somewhere else."""

        project = project_from_context(
            _context(assets=f"{__name__}:FACTORY_ASSETS", declarations=str(tmp_path))
        )
        assert project.definitions().declared_keys == []


class TestTheKeyNamesTheFileItCameFrom:
    """A key read off a directory is a key into this format's own keyspace.

    It used to be the file's STEM, which threw away both the directory and the
    suffix. That was survivable while nothing wrote: the three parsers use the
    key as an origin label in notes, so `'orders'` and `'declarations/orders.yml'`
    read about the same to a human.

    It stops being survivable the moment an edit has to land. dex asks a format
    where an edit of a given kind goes, and the answer is a key into whatever
    that format's own view returned - then checks it against the surface the
    format declared it owns. A bare stem is in no surface, so a format keyed by
    one can name no honest region of itself.

    **One parser reads the key as data rather than as a label**, and that is the
    assertion below that matters most: `parse_source_declarations` takes the key
    to be the model doing the reading. Widening the key without moving that
    reading would rename every reader after a file path, silently, and the
    "sources declared as read by models the graph does not build" note would fire
    on every source in a working project.
    """

    def test_a_note_names_the_directory_and_the_suffix(self, tmp_path):
        """The loud arm: what the widened key buys is provenance a reader can act
        on. `'broken'` names something the reader has to go looking for."""

        directory = tmp_path / "declarations"
        directory.mkdir()
        (directory / "broken.yml").write_text(malformed_yaml(), encoding="utf-8")

        project = project_from_context(
            _context(assets=f"{__name__}:FACTORY_ASSETS", declarations=str(directory))
        )

        notes = project.definitions().notes
        assert any("declarations/broken.yml" in note for note in notes), notes

    def test_the_reader_of_a_source_is_still_the_model_not_the_path(self, tmp_path):
        """The quiet arm, and the one that discriminates.

        `read_by` is a model name, taken from the key. If the widened key reached
        it unchanged, every reader would be named `sources/fact_orders.yml`, no
        model would match, and `declarations()` would carry a note saying the
        graph builds none of them - a working project reporting itself broken.
        """

        directory = tmp_path / "sources"
        directory.mkdir()
        (directory / "dim_date.yml").write_text(
            a_source_declaration(), encoding="utf-8"
        )

        project = project_from_context(
            _context(assets=f"{__name__}:FACTORY_ASSETS", sources=str(directory))
        )
        definitions = project.definitions()

        source = project._project.declarations().sources[0]
        assert source.read_by == ("dim_date",), source.read_by
        assert not [n for n in definitions.notes if "does not build" in n]

    def test_a_source_says_where_it_was_declared(self, tmp_path):
        """`declared_in` existed and was never set, so `SourceTable.path` was
        always `None`.

        The provenance was in the caller's hand at read time and thrown away one
        line later, which is the shape this package has recorded against itself
        before: a limitation its own parser created. It is what an analyst sees
        beside a `dangling_source` finding.
        """

        directory = tmp_path / "sources"
        directory.mkdir()
        (directory / "dim_date.yml").write_text(
            a_source_declaration(), encoding="utf-8"
        )

        project = project_from_context(
            _context(assets=f"{__name__}:FACTORY_ASSETS", sources=str(directory))
        )

        source = project._project.declarations().sources[0]
        assert source.declared_in == "sources/dim_date.yml"
        assert project.transform_layer().sources[0].path == "sources/dim_date.yml"

    def test_a_hand_built_project_keys_by_nothing_in_particular_and_still_works(self):
        """The other quiet arm: the key is a label, not a schema.

        A project built in memory - by the conformance suite, by a host holding
        its own text, by `artifact.loads`, which carries stems - passes whatever
        it has. Nothing here may start requiring a path-shaped key, because an
        artifact has no directory to have come from and inventing one would be
        the fabricated provenance `declared_in` exists to avoid.
        """

        project = DagsterProject(
            MODELS,
            source_declarations={"fact_orders": a_source_declaration()},
        )
        source = project.declarations().sources[0]

        assert source.read_by == ("fact_orders",)
        assert source.declared_in is None


def _write_artifact(directory, **overrides):
    """A valid artifact on disk, built through the real writer.

    Hand-rolling the JSON here would test this file's idea of the shape rather
    than the one `dumps` produces, which is exactly the drift the artifact exists
    to prevent.
    """

    from dagster_dex.artifact import dumps
    from dagster_dex.model import ProjectModel

    payload = {
        "name": "demo_project",
        "models": [ProjectModel(name="dim_date", layer="gold")],
        "generated_at": "2026-08-12T07:00:00Z",
        "declaration_sources": {"dim_date": a_single_key_declaration()},
    }
    payload.update(overrides)
    path = directory / "demo_project.json"
    path.write_text(dumps(**payload), encoding="utf-8")
    return path


class TestTheArtifactPath:
    """Reading a project somebody else reduced.

    The reason this option exists is latency: reducing a real graph imports a
    code location, which builds every asset definition in it, and a host that
    builds a project per command pays that on every request. These assertions
    are about the contract, not the timing -- timing is a deployment's own
    measurement, made where the graph lives.
    """

    def test_it_builds_the_same_project_the_graph_would(self, tmp_path):
        """The load-bearing arm. A declared key reaching dex through the artifact
        is the whole point; anything less makes this an expensive no-op."""

        path = _write_artifact(tmp_path)
        project = project_from_context(_context(artifact=str(path)))

        assert project.name == "dagster"
        keys = project.definitions().declared_keys
        assert [(k.model, k.column) for k in keys] == [("dim_date", "date")]

    def test_an_artifact_with_no_declarations_reads_as_empty(self, tmp_path):
        """The quiet arm. Without it, the assertion above is equally consistent
        with declarations arriving from somewhere other than the artifact."""

        path = _write_artifact(tmp_path, declaration_sources={})
        project = project_from_context(_context(artifact=str(path)))
        assert project.definitions().declared_keys == []

    def test_a_missing_artifact_is_refused_rather_than_read_as_empty(self, tmp_path):
        """The negative control that makes the empty case above safe.

        An unreadable artifact yielding an empty project is the one outcome that
        must not ship: an empty project is VALID, so it is indistinguishable from
        a warehouse that genuinely declares nothing, and dex would report "no
        declared joins" for what is really a broken deploy -- silently, and
        forever. Deliberately different from a directory-keyed format, where dex
        degrades to an empty view; there, "no project" is an ordinary state of
        the repo, and here the path was named explicitly.
        """

        missing = tmp_path / "never_written.json"
        with pytest.raises(ValueError, match="does not exist"):
            project_from_context(_context(artifact=str(missing)))

    def test_an_unreadable_artifact_is_refused_by_path(self, tmp_path):
        path = tmp_path / "demo_project.json"
        path.write_text("{not json at all", encoding="utf-8")
        with pytest.raises(ValueError, match="unusable"):
            project_from_context(_context(artifact=str(path)))

    def test_an_unknown_schema_version_is_refused(self, tmp_path):
        """Equality, not a floor: a reader meeting a version it does not know
        cannot tell 'newer and compatible' from 'newer and reinterpreted'."""

        import json

        from dagster_dex.artifact import SCHEMA_VERSION

        path = _write_artifact(tmp_path)
        document = json.loads(path.read_text(encoding="utf-8"))
        document["schema_version"] = SCHEMA_VERSION + 1
        path.write_text(json.dumps(document), encoding="utf-8")

        with pytest.raises(ValueError, match="schema_version"):
            project_from_context(_context(artifact=str(path)))

    def test_naming_both_sources_is_refused(self, tmp_path):
        """They are two different projects -- one live, one a snapshot -- so
        preferring either would serve a project nobody chose."""

        path = _write_artifact(tmp_path)
        with pytest.raises(ValueError, match="exactly one of"):
            project_from_context(
                _context(artifact=str(path), assets=f"{__name__}:FACTORY_ASSETS")
            )

    @pytest.mark.parametrize("option", ["semantics", "sources", "name"])
    def test_options_the_artifact_answers_for_itself_are_refused(self, tmp_path, option):
        """Refused rather than ignored or honored: each of these modifies nothing
        while reading as the live source, and a `name:` would lose to the file
        without saying so.

        **The assertion here was `match=option`, and it could not discriminate.**
        The refusal sentence carries the literal words "declarations" and "name"
        whichever option fired, so every arm passed on prose. That hid a real
        change: when `declarations` was admitted beside `artifact:`, this test
        stayed green on `_resolve_dir`'s "is not a directory" instead, for an
        option that is no longer refused at all. Matched on the phrase that names
        the option now, which is the part that can only come from this branch.
        """

        path = _write_artifact(tmp_path)
        with pytest.raises(ValueError, match=f"cannot honor {option} alongside"):
            project_from_context(_context(**{"artifact": str(path), option: "x"}))

    def test_the_refused_set_is_exactly_the_one_parametrized_above(self):
        """The coherence arm, and the reason the parametrize can be trusted.

        That list was a hand-copied duplicate of the frozenset with nothing tying
        the two together, so a member added to one and not the other was untested
        and silent. Pinned from the outside, the way `_KNOWN_OPTIONS` already is.
        """

        import dagster_dex.dex as dex_module

        assert dex_module._ARTIFACT_INAPPLICABLE == {"semantics", "sources", "name"}

    def test_a_relative_artifact_with_no_repo_root_is_refused(self):
        with pytest.raises(ValueError, match="repo_root"):
            project_from_context(_context(artifact="some/relative/demo_project.json"))


def _artifact_with_a_directory(tmp_path, *, artifact_declares=True):
    """An artifact and a declarations directory that DISAGREE, on purpose.

    The two have to differ in BOTH directions or "the directory superseded the
    artifact" is indistinguishable from "the artifact was read as usual" and from
    "nothing parsed at all". `stale_only` is carried only by the artifact and is
    on no file; `fact_orders` is on a file and in no artifact.

    The artifact's key is a bare stem, which is what a real one carries and the
    fact the whole design turns on -- see `_project_from_artifact`.
    """

    directory = tmp_path / "declarations"
    directory.mkdir(exist_ok=True)
    (directory / "fact_orders.yml").write_text(
        a_single_key_declaration(model="fact_orders", column="order_id"),
        encoding="utf-8",
        newline="\n",
    )
    sources = (
        {"dim_date": a_single_key_declaration(model="dim_date", column="stale_only")}
        if artifact_declares
        else {}
    )
    path = _write_artifact(tmp_path, declaration_sources=sources)
    return path, directory


class TestAnArtifactWithADeclarationsDirectory:
    """The one option admitted beside `artifact:`, and why it supersedes.

    An artifact keys declarations by a bare stem and must keep doing so; a bare
    stem is inside no editing surface; so an edit view built from the artifact's
    text is empty and every apply against it is a conflict on a file that plainly
    exists. The directory therefore has to be read, which makes it the
    declarations rather than merely a place -- and the artifact's copy is what
    loses. That is a supersession, so it is disclosed rather than silent.
    """

    def test_it_reaches_the_write_tier(self, tmp_path):
        from exmergo_dex_core.adapters.project import (
            EditableProject,
            PlacingProject,
            tier_of,
        )

        path, directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )

        assert tier_of(project) == 3
        assert isinstance(project, EditableProject)
        assert isinstance(project, PlacingProject)

    def test_the_directory_supersedes_the_artifacts_declarations(self, tmp_path):
        """The loud arm. The artifact's tracer is gone and the directory's own
        declaration is there, so this is supersession rather than either side
        being dropped."""

        path, directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )

        keys = {(k.model, k.column) for k in project.definitions().declared_keys}
        assert keys == {("fact_orders", "order_id")}

    def test_the_artifact_alone_still_declares_what_it_carries(self, tmp_path):
        """The quiet arm, and the one that makes the loud one mean anything.

        Without it, an empty result above is equally consistent with an artifact
        whose declarations never parsed in the first place.
        """

        path, _directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(_context(artifact=str(path)))

        keys = {(k.model, k.column) for k in project.definitions().declared_keys}
        assert keys == {("dim_date", "stale_only")}

    def test_the_supersession_is_disclosed(self, tmp_path):
        """Asserted on the PROJECT, never on whatever computes the note.

        This package got that wrong once and guards it now: a check reading the
        source of a value cannot see the value failing to arrive. `notes` is the
        channel a lossy mapping discloses itself through, and dropping the
        artifact's declaration text without saying so is exactly a lossy mapping.
        """

        path, directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )

        assert any("superseded" in note for note in project.notes())

    def test_nothing_is_claimed_when_there_is_nothing_to_supersede(self, tmp_path):
        """The disclosure's own quiet arm. An artifact carrying no declarations
        loses nothing, and reporting a loss that did not happen is the same
        defect as hiding one that did, pointing the other way."""

        from exmergo_dex_core.adapters.project import tier_of

        path, directory = _artifact_with_a_directory(tmp_path, artifact_declares=False)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )

        assert not any("superseded" in note for note in project.notes())
        assert tier_of(project) == 3

    def test_a_missing_directory_is_refused_rather_than_declining_the_tier(
        self, tmp_path
    ):
        """Read as "nothing is editable", a typo here would decline the write
        tier -- and a declined tier is indistinguishable from a format that never
        had one. Same reasoning as a missing artifact, and it bites harder."""

        path = _write_artifact(tmp_path)
        with pytest.raises(ValueError, match="is not a directory"):
            project_from_context(
                _context(artifact=str(path), declarations=str(tmp_path / "nope"))
            )

    def test_an_empty_directory_is_accepted_at_the_full_tier(self, tmp_path):
        """The other arm of the refusal above, and it is a CONTRACT, not a gap.

        A consumer's provisioning order can legitimately create the directory
        before its first content arrives, so first boot depends on empty being
        admitted: the project reaches the tier with an empty editing view, and
        the view fills as files do. A missing directory means a wrong path; an
        empty one means a true state. Tightening this into a refusal is a
        breaking change to that provisioning order - this test going red is the
        signal that a consumer's deploy-order argument needs rewriting with it.
        """

        from exmergo_dex_core.adapters.project import tier_of

        path = _write_artifact(tmp_path)
        directory = tmp_path / "declared"
        directory.mkdir()
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )
        assert tier_of(project) == 3
        assert project.load().files == {}

    def test_the_directory_parent_is_the_project_root(self, tmp_path):
        """The derivation is a guarantee, and changing it waits for 2.0.

        Keys are `<directory-name>/<file>` relative to the parent, and
        downstream tooling stores plans relative to that root - a plan made
        against one checkout applies against another only because both derive
        the same root from the same configured path. Changing the derivation
        relocates every stored plan's project_dir; this pin is where the rule
        goes red.
        """

        path, directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )
        assert project.load().root == str(directory.parent)

    def test_the_edit_lands_in_the_directory_that_was_named(self, tmp_path):
        """Placement has to name the directory given here, not the one an
        `assets:` project would have had. The key it returns is what the surface
        check then admits, so the two agreeing is the write path working."""

        from exmergo_dex_core.transform.plans import EditKind

        path, directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )

        assert project.edit_path(EditKind.SCHEMA_YML, "dim_date") == (
            "declarations/dim_date.yml"
        )
        assert project.editing_surface() == ["declarations"]


def _editable(tmp_path, files=None):
    """The format built the way a host builds it, with declarations on disk.

    Through `project_from_context` rather than by constructing the class, because
    which class gets built IS the decision under test. Reaching for
    `EditableDexProject` directly would assert that the class works and say
    nothing about whether anything ever returns one.
    """

    directory = tmp_path / "declarations"
    directory.mkdir(exist_ok=True)
    files = {"orders.yml": a_single_key_declaration(model="dim_date")} if files is None else files
    for name, text in files.items():
        (directory / name).write_text(text, encoding="utf-8", newline="\n")

    return project_from_context(
        _context(assets=f"{__name__}:FACTORY_ASSETS", declarations=str(directory))
    )


class TestWhichClassTheFactoryBuilds:
    """The write tier is per instance, and the factory is where that is decided.

    Both dex-core protocols are `runtime_checkable`, so they match on methods
    being present. That makes the decision structural: it cannot be a flag, and
    it cannot be a refusal at call time, because a caller finding out by
    receiving an empty result that looks like success is what the tiers exist to
    prevent. So the assertions come in pairs - a build that reaches the tier, and
    a build that must not.
    """

    def test_declarations_on_disk_reach_the_write_tier(self, tmp_path):
        from exmergo_dex_core.adapters.project import (
            EditableProject,
            PlacingProject,
            tier_of,
        )

        project = _editable(tmp_path)

        assert tier_of(project) == 3
        assert isinstance(project, EditableProject)
        assert isinstance(project, PlacingProject)

    def test_no_declaration_directory_stays_at_tier_two(self):
        """A project with nowhere for the one kind this format places should
        decline, which upstream says more directly than answering None for every
        kind would."""

        from exmergo_dex_core.adapters.project import (
            EditableProject,
            PlacingProject,
            tier_of,
        )

        project = project_from_context(_context(assets=f"{__name__}:FACTORY_ASSETS"))

        assert tier_of(project) == 2
        assert not isinstance(project, EditableProject)
        assert not isinstance(project, PlacingProject)

    def test_an_artifact_built_project_stays_at_tier_two(self, tmp_path):
        """The half that rots, and the reason the class is split at all.

        An artifact ALONE is a JSON file carrying `{name: text}` with no directory
        behind it. Put `write_edits` on the shared class and this instance claims
        the write tier, then has to refuse every edit it is handed.
        """

        from exmergo_dex_core.adapters.project import (
            EditableProject,
            PlacingProject,
            tier_of,
        )

        path = _write_artifact(tmp_path)
        project = project_from_context(_context(artifact=str(path)))

        assert tier_of(project) == 2
        assert not isinstance(project, EditableProject)
        assert not isinstance(project, PlacingProject)

    def test_an_artifact_told_where_the_declarations_are_reaches_the_write_tier(
        self, tmp_path
    ):
        """The fourth arm, and the one that makes the third arm's reason exact.

        "An artifact has no directory behind it" was true of every artifact-built
        project and is now true only of one built from an artifact ALONE. The
        decision is still which class gets built, and it still turns on a
        declarations directory being present -- what changed is that the live
        graph is no longer the only way to have one.
        """

        from exmergo_dex_core.adapters.project import (
            EditableProject,
            PlacingProject,
            tier_of,
        )

        path, directory = _artifact_with_a_directory(tmp_path)
        project = project_from_context(
            _context(artifact=str(path), declarations=str(directory))
        )

        assert tier_of(project) == 3
        assert isinstance(project, EditableProject)
        assert isinstance(project, PlacingProject)


class TestPlacement:
    def test_one_kind_resolves_and_the_rest_decline(self, tmp_path):
        """`None` per kind is the answer this seam was built to allow.

        A model here is a node in a running asset graph, so an authored
        `MODEL_SQL` would be regenerated away; the declared keys are hand-written
        YAML that nothing regenerates. One path and several `None`s is a
        complete, honest answer rather than a partial implementation.
        """

        from exmergo_dex_core.transform.plans import EditKind

        project = _editable(tmp_path)

        placed = {
            kind: project.edit_path(kind, "orders")
            for kind in EditKind
            if project.edit_path(kind, "orders") is not None
        }

        assert placed == {EditKind.SCHEMA_YML: "declarations/orders.yml"}

    @pytest.mark.parametrize(
        "file",
        ["DIM_DATE.yml", "dim_date.yaml"],
        ids=["upper-case", "yaml-suffix"],
    )
    def test_a_tables_one_declaration_is_placed_whatever_the_case(self, tmp_path, file):
        """#141. Snowflake reports an unquoted identifier in upper case, and the
        table's own spelling named `declarations/DIM_DATE.yml`, a file a project
        writing `dim_date.yml` does not have. The declaration the project has is
        placed, whichever case either side spells it in and under either suffix
        the directory is read for. An upper-case file is the workaround #141
        records, so it stays placed for a lower-case table too."""

        from exmergo_dex_core.transform.plans import EditKind

        project = _editable(tmp_path, {file: a_single_key_declaration(model=file.split(".")[0])})

        for table in ("DIM_DATE", "dim_date", "Dim_Date"):
            assert project.edit_path(EditKind.SCHEMA_YML, table) == f"declarations/{file}", table

    @pytest.mark.parametrize(
        "files",
        [("dim_date.yml", "DIM_DATE.yml"), ("dim_date.yml", "dim_date.yaml")],
        ids=["differing-by-case", "differing-by-suffix"],
    )
    def test_two_declarations_a_table_could_name_place_nothing(self, tmp_path, files):
        """Neither the warehouse's case nor a suffix is evidence for one file
        over the other, so placement declines rather than guess, as it does for
        a file declaring several models. Reconcile reports the table as having
        nowhere to land. The table's own spelling, which one of these files
        matches exactly, was placed before #141.

        Built from text rather than through `_editable`: a case-insensitive
        filesystem, the default on Windows and macOS, cannot hold the first
        pair, and the view placement reads is built from the text either way.
        """

        from exmergo_dex_core.transform.plans import EditKind

        from dagster_dex.dex import EditableDexProject
        from dagster_dex.project import EditableDagsterProject

        text = a_single_key_declaration(model="dim_date")
        project = EditableDexProject(
            EditableDagsterProject(
                [],
                root=tmp_path,
                surface=("declarations",),
                declaration_sources={f"declarations/{file}": text for file in files},
            ),
            declarations_prefix="declarations",
        )

        for table in ("DIM_DATE", "dim_date", "Dim_Date"):
            assert project.edit_path(EditKind.SCHEMA_YML, table) is None, table

    def test_a_sibling_directory_holds_no_candidate(self, tmp_path):
        """Only the declarations directory is searched. The factory puts a
        `semantics` directory beside it into the surface and the view, so its
        `dim_date.yml` is among what placement reads, and counting it would
        turn the one declaration into two."""

        from exmergo_dex_core.transform.plans import EditKind

        for name, text in (
            ("declarations", a_single_key_declaration(model="dim_date")),
            ("semantics", a_semantic_definition()),
        ):
            (tmp_path / name).mkdir()
            (tmp_path / name / "dim_date.yml").write_text(text, encoding="utf-8", newline="\n")
        project = project_from_context(
            _context(
                assets=f"{__name__}:FACTORY_ASSETS",
                declarations=str(tmp_path / "declarations"),
                semantics=str(tmp_path / "semantics"),
            )
        )

        assert "semantics/dim_date.yml" in project.load().files
        assert project.edit_path(EditKind.SCHEMA_YML, "DIM_DATE") == "declarations/dim_date.yml"

    def test_every_placement_lands_inside_the_declared_surface(self, tmp_path):
        """The two answers have to describe the same project.

        Containment is checked against `editing_surface()` at plan time whatever
        `edit_path` returned, so a placement outside it is an edit built and then
        refused - and the refusal reads as dex declining rather than as this
        format contradicting itself.
        """

        from exmergo_dex_core.transform.plans import EditKind, contained_key

        project = _editable(tmp_path)
        surface = project.editing_surface()

        for kind in EditKind:
            path = project.edit_path(kind, "orders")
            if path is not None:
                contained_key(path, surface)

    def test_the_declared_surface_cannot_reach_outside_the_project(self, tmp_path):
        from pathlib import PurePosixPath

        for prefix in _editable(tmp_path).editing_surface():
            candidate = PurePosixPath(str(prefix).replace("\\", "/"))
            assert not candidate.is_absolute() and ".." not in candidate.parts


class TestTheViewTheCallersActuallyRequire:
    """`load()` was declared by no protocol until dex-core 1.7.0 put it on
    `PlacingProject` (our `exmergo/dex#328`), while two callers required it.

    `transform.plans.plan` calls it to pin each edit against the file it would
    change, and `maintain.commands` calls it before reconcile builds a proposal.
    Before the declaration a format could satisfy `EditableProject` and
    `PlacingProject` in full, pass both shipped conformance contracts, and fail
    at the first real reconcile. These assertions predate the contract's and
    stay: they pin OUR view's shape, which the contract does not.
    """

    def test_it_carries_the_files_and_their_hashes(self, tmp_path):
        view = _editable(tmp_path).load()

        assert set(view.files) == {"declarations/orders.yml"}
        entry = view.files["declarations/orders.yml"]
        assert entry.content and entry.sha256

    def test_it_is_not_a_dbt_view_which_is_what_routes_the_neutral_branch(
        self, tmp_path
    ):
        """`plans.plan` asks the VIEW whether dbt's checks apply, rather than
        asking the class that produced it - deliberately, so the seam does not
        become the `isinstance(project, DbtProject)` gate it replaced. Handing
        back a dbt view would opt this format into dbt's macro-path and
        root-manifest rules and then be refused by them."""

        from exmergo_dex_core.dbt_project import DbtProjectView

        assert not isinstance(_editable(tmp_path).load(), DbtProjectView)

    def test_the_root_is_what_the_keys_are_relative_to(self, tmp_path):
        from pathlib import Path

        view = _editable(tmp_path).load()

        assert (Path(view.root) / "declarations/orders.yml").is_file()


class TestWriteEditsAcrossTheBoundary:
    """dex-core's write tier, translated. Both arms, because neither is worth
    much alone: the refusal is satisfied by a writer that never writes."""

    def _an_edit(self, project, content="models: []\n"):
        from exmergo_dex_core.dbt_project import Edit

        current = project.load().files["declarations/orders.yml"]
        return Edit(
            path="declarations/orders.yml",
            new_content=content,
            old_content_hash=current.sha256,
        )

    def test_a_clean_apply_reports_what_it_wrote(self, tmp_path):
        project = _editable(tmp_path)
        result = project.write_edits([self._an_edit(project)], tmp_path)

        assert result.written == ["declarations/orders.yml"]
        assert result.conflicts == []

    def test_an_unconfirmed_apply_refuses_a_target_that_moved(self, tmp_path):
        project = _editable(tmp_path)
        edit = self._an_edit(project)

        target = tmp_path / "declarations/orders.yml"
        target.write_text("models: [{name: edited_by_a_human}]\n", encoding="utf-8")
        before = target.read_text(encoding="utf-8")

        result = project.write_edits([edit], tmp_path)

        assert target.read_text(encoding="utf-8") == before
        assert result.written == []
        # `transform apply` reads exactly these two to tell a refusal from an
        # apply, and they fail closed in opposite directions.
        assert [c.path for c in result.conflicts] == ["declarations/orders.yml"]
        assert result.conflicts[0].expected_sha256 != result.conflicts[0].found_sha256

    def test_a_confirmed_apply_overrides(self, tmp_path):
        project = _editable(tmp_path)
        edit = self._an_edit(project)

        target = tmp_path / "declarations/orders.yml"
        target.write_text("models: [{name: edited_by_a_human}]\n", encoding="utf-8")

        result = project.write_edits([edit], tmp_path, confirmed=True)

        assert result.written == ["declarations/orders.yml"]
        assert target.read_text(encoding="utf-8") == "models: []\n"

    def test_a_delete_crosses_as_a_delete(self, tmp_path):
        """`op` is orthogonal to `kind` upstream, and a delete carries no
        content. Reading `new_content` alone would turn every delete into an
        upsert of `None`, which the neutral model refuses."""

        from exmergo_dex_core.dbt_project import Edit, EditOp

        project = _editable(tmp_path)
        current = project.load().files["declarations/orders.yml"]
        result = project.write_edits(
            [
                Edit(
                    path="declarations/orders.yml",
                    op=EditOp.DELETE,
                    old_content_hash=current.sha256,
                )
            ],
            tmp_path,
        )

        assert result.written == ["declarations/orders.yml"]
        assert not (tmp_path / "declarations/orders.yml").exists()

    def test_the_callers_directory_wins_over_the_configured_one(self, tmp_path):
        """The plan is the authority on where its own hashes came from.

        This instance points wherever the engine was configured when it was
        built; the plan points where it was pinned. The two agreeing is the
        common case rather than a guarantee, and the disagreement is silent - so
        `transform apply` passes the plan's directory and it has to win.
        """

        project = _editable(tmp_path)
        edit = self._an_edit(project)

        elsewhere = tmp_path / "elsewhere"
        (elsewhere / "declarations").mkdir(parents=True)
        (elsewhere / "declarations/orders.yml").write_text(
            (tmp_path / "declarations/orders.yml").read_text(encoding="utf-8"),
            encoding="utf-8",
            newline="\n",
        )

        result = project.write_edits([edit], elsewhere)

        assert result.written == ["declarations/orders.yml"]
        assert (elsewhere / "declarations/orders.yml").read_text(
            encoding="utf-8"
        ) == "models: []\n"
        assert (tmp_path / "declarations/orders.yml").read_text(
            encoding="utf-8"
        ) != "models: []\n"


class TestAnEditASchemaRefusesIsRed:
    """The calibration of `edits_written`: a planted edit either schema
    refuses is recorded and refused. The record is emptied before teardown,
    so this test's own planted write does not also redden its teardown."""

    def test_a_planted_edit_is_refused(self, tmp_path, edits_written):
        from exmergo_dex_core.dbt_project import Edit

        project = _editable(tmp_path)
        current = project.load().files["declarations/orders.yml"]
        planted = "models:\n  - name: dim_date\n    columns: date\n"
        result = project.write_edits(
            [Edit(path="declarations/orders.yml", new_content=planted, old_content_hash=current.sha256)],
            tmp_path,
        )

        assert result.written == ["declarations/orders.yml"]
        refused = _refused(edits_written)
        assert any(
            finding.startswith("write_edits declarations/orders.yml against latest: $.models[0].columns")
            for finding in refused
        ), refused
        edits_written.clear()


#: A declaration the way a person writes one: a header, an inline comment on
#: the model, one on a test, and a trailing line. Four comments in four
#: positions, because a reprint loses all of them and a splice loses none, and
#: anything in between would be a third behaviour worth seeing.
COMMENTED_DECLARATION = """# dim_date: the calendar spine. Hand-written, version-controlled.
version: 2
models:
  - name: dim_date  # one row per day
    columns:
      - name: date
        tests:
          - unique  # the grain
          - not_null
      - name: is_weekend
# trailing comment: keep me
"""

#: The engine minor in which reconcile began splicing a declaration instead
#: of reprinting it, in `maintain/declare.py`, new in that release
#: (exmergo/dex#432, closing our exmergo/dex#429, released in 1.10.0). A fact
#: about upstream's release history, which is why it may be written down:
#: released versions do not change.
SPLICE_FROM = (1, 10)


def _engine_minor() -> tuple[int, int]:
    import importlib.metadata as md

    major, minor = md.version("exmergo-dex-core").split(".")[:2]
    return int(major), int(minor)


def _reconcile_and_apply(tmp_path, declaration, *findings):
    """Reconcile the findings over `declaration` with no profiled baseline, then
    plan and apply whatever edit came back through this format.

    Returns the proposals and the declaration as it reads afterwards, which is
    the original when reconcile produced no edit: below 1.10.0 a schema finding
    with no baseline is advisory, and that is one of the arms under test rather
    than a reason to stop.
    """

    from exmergo_dex_core.maintain import reconcile
    from exmergo_dex_core.maintain.snapshot import Snapshot
    from exmergo_dex_core.storage.memory import MemoryStore
    from exmergo_dex_core.transform import plans

    project = _editable(tmp_path, {"dim_date.yml": declaration})
    proposals, edits, _warnings = reconcile.build(
        list(findings),
        Snapshot(created_at="2026-01-01T00:00:00Z"),
        None,
        project.load(),
        placement=project,
    )
    if edits:
        store = MemoryStore()
        plan, _diffs, _plan_warnings = plans.plan(
            "reconcile one finding",
            edits,
            repo_root=tmp_path,
            store=store,
            project_format=project,
        )
        result = plans.apply(plan.plan_id, repo_root=tmp_path, store=store, project_format=project)
        assert result.written == ["declarations/dim_date.yml"], result
        assert not result.conflicts, result

    return proposals, (tmp_path / "declarations" / "dim_date.yml").read_text(encoding="utf-8")


def _apply_a_unique_test(tmp_path, declaration=COMMENTED_DECLARATION, column="is_weekend"):
    """Reconcile a lost grain on `column`, then plan and apply the edit through
    this format, and return the declaration as it reads afterwards."""

    from exmergo_dex_core.maintain.drift import DriftFinding

    finding = DriftFinding(
        axis="grain",
        code="key_lost_uniqueness",
        identifier="warehouse.analytics.dim_date",
        column=column,
        detail="the declared grain no longer holds",
    )
    proposals, after = _reconcile_and_apply(tmp_path, declaration, finding)
    assert after != declaration, f"reconcile produced no edit for the grain finding; proposals: {proposals!r}"
    return after


class TestReconcileWritesIntoTheDeclarationRatherThanReprintingIt:
    """#88: the harvest drill of 2026-09-03 came back with every comment gone.

    A reconcile plan's content at dex-core 1.9.2 was a whole-document reprint of
    the declaration, so applying it through this format's `write_edits` (which
    writes the bytes the plan carries and re-serialises nothing) dropped every
    comment a person had written. A downstream deployment carries a red
    warning in its harvest RUNBOOK and its `harvest_apply.py` to read the diff
    for that. dex-core 1.10.0 changed the content to a byte-span splice into
    the original.

    **Two arms in one test, and no skip.** Below 1.10.0 the reprint is asserted
    - reproduced on the wheel, which is what #88 asked, instead of cited from
    the drill - and from 1.10.0 the splice is. A version-gated skip would have
    read green at the demonstrated pin (1.8.0) while asserting nothing there;
    this way `suite` at 1.8.0 pins the reason the warning exists and
    `engine-ends` at the ceiling pins the reason it can go. The finding is
    `key_lost_uniqueness`, the one the drill applied: a `column_added` finding
    is advisory below 1.10.0 with no profiled baseline and produces no edit, so
    it cannot show the reprint at all (measured 2026-09-09, on #88).
    """

    def test_the_unique_test_is_read_back_as_a_declared_key_at_every_engine(self, tmp_path):
        """The parse, not the spelling: the splice writes `tests: [unique]`, a
        flow sequence, and the reprint writes a block sequence. Both are the
        same declared key to this package's reader, which is the property the
        whole loop depends on."""

        from dagster_dex.declarations import parse_declarations

        after = _apply_a_unique_test(tmp_path)
        keys, _joins, _notes = parse_declarations({"declarations/dim_date.yml": after})

        assert {(k.model, k.columns) for k in keys} == {
            ("dim_date", ("date",)),
            ("dim_date", ("is_weekend",)),
        }, after

    def test_comments_survive_from_the_splicing_engine_and_are_lost_before_it(self, tmp_path):
        import importlib.metadata as md

        after = _apply_a_unique_test(tmp_path)
        comments = re.findall(r"#[^\n]*", COMMENTED_DECLARATION)
        lost = [comment for comment in comments if comment not in after]
        engine = md.version("exmergo-dex-core")

        if _engine_minor() >= SPLICE_FROM:
            assert lost == [], (
                f"dex-core {engine} splices a declaration since 1.10.0, yet applying a "
                f"reconcile edit through this format lost these comments: {lost}"
            )
            # Every original line is still there, in order: the splice inserted
            # and touched nothing else. Asserted as a subsequence rather than as
            # exact bytes so the spelling of the inserted line stays upstream's.
            # `in` on an ITERATOR consumes it up to the match, so each original
            # line must appear after the previous one was found - that is what
            # makes this an order check and not a membership check.
            remaining = iter(after.splitlines())
            for line in COMMENTED_DECLARATION.splitlines():
                assert line in remaining, f"the original line {line!r} is gone or reordered:\n{after}"
        else:
            assert lost == comments, (
                f"dex-core {engine} predates the splice and reprints the whole document, "
                f"which is why a downstream deployment's harvest warning exists. It should "
                f"have lost every comment here and lost {lost}. If it lost none, SPLICE_FROM is stale "
                "and that warning is dead one version earlier than recorded."
            )


#: A declaration with a comment on every line a schema edit can replace, and
#: on lines none of them touches. The edit that replaces a line takes that
#: line's comment with it, and that one comment is the only loss a splice may
#: have. So each case below names its loss, and a reprint, which loses all
#: eight, reads differently from a splice, which loses one or none (#88, *How
#: we would know it worked*).
#:
#: No full-line comment sits directly above a column a case drops. Whether one
#: goes with the column is upstream's decision (exmergo/dex#764, released in
#: 1.15.2) and is pinned in upstream's own suite, so a fixture here that leaned
#: on it would be a second copy of that pin, and one that went red on the
#: release changing it.
COMMENTED_FOR_SCHEMA_DRIFT = """# dim_date: the calendar spine. Hand-written, version-controlled.
version: 2
models:
  - name: dim_date  # one row per day
    columns:
      - name: date
        tests:
          - unique  # the grain
          - not_null  # never empty
      - name: is_weekend  # boolean
        tests: [not_null]  # flow list
      - name: fiscal_year  # last column
# trailing comment: keep me
"""


def _schema_finding(code, column, **data):
    from exmergo_dex_core.maintain.drift import DriftFinding

    return DriftFinding(
        axis="schema",
        code=code,
        identifier="warehouse.analytics.dim_date",
        column=column,
        detail=f"{code} on {column}",
        data=data,
    )


def _column_entry(text, column):
    """The lines of `column`'s entry in a declaration: its `- name:` line and
    every line indented deeper beneath it. `None` when no entry names it.

    Line-based on purpose, like the order check that reads it: what is under
    test is the text the splice wrote, not what a YAML loader makes of it."""

    lines = text.splitlines()
    pattern = re.compile(rf"^(\s*)- name: {re.escape(column)}(\s|#|$)")
    for start, line in enumerate(lines):
        match = pattern.match(line)
        if match is None:
            continue
        indent = len(match.group(1))
        entry = [line]
        for below in lines[start + 1 :]:
            if below.strip() and len(below) - len(below.lstrip()) <= indent:
                break
            entry.append(below)
        return entry
    return None


#: What each `landed` value asserts of the column's entry after the edit. The
#: comments lost cannot say this on their own: the original with only the
#: replaced lines' comments stripped loses the same comments and changes
#: nothing, and so does an insertion of the wrong column.
LANDED = {
    "present": lambda entry: entry is not None,
    "absent": lambda entry: entry is None,
    "nullable": lambda entry: entry is not None and not any("not_null" in line for line in entry),
    "not-null": lambda entry: entry is not None and any("not_null" in line for line in entry),
}


def _as_landed(column, landed):
    """`COMMENTED_FOR_SCHEMA_DRIFT` parsed, with the one change `landed` names
    made to `column`: the document a right splice parses to (#143).

    Built from the original rather than from the engine's output, and compared
    whole, so a column declared twice or a test that belongs to no column
    differs from it, and so does a document declaring nothing. An added column
    goes last, where the engine puts it.
    """

    import yaml

    document = yaml.safe_load(COMMENTED_FOR_SCHEMA_DRIFT)
    columns = document["models"][0]["columns"]
    if landed == "present":
        columns.append({"name": column})
    elif landed == "absent":
        columns[:] = [entry for entry in columns if entry["name"] != column]
    else:
        (entry,) = [entry for entry in columns if entry["name"] == column]
        kept = [test for test in entry.get("tests") or [] if test != "not_null"]
        entry["tests"] = kept + (["not_null"] if landed == "not-null" else [])
    return document


def _normalised(document):
    """`document` with each entry's `tests` and `data_tests` read as one list
    of test names, and an empty list dropped.

    dbt and `parse_declarations` read the two keys alike, and an emptied list
    says what a removed one does; the engine removes the key. So the comparison
    is of what a document declares rather than of how it spells it.

    A test is read by name, through the reader `parse_declarations` uses
    (`_test_names`), so `{not_null: {config: ...}}` reads as `not_null`. dex
    renders a test it writes with a `config:` since exmergo/dex@48634545
    (exmergo/dex pull request 1348), and as a bare name before it; the name is
    what a declaration says, and both sides compare alike (#212). The payload
    is not compared, so a written test whose `config:` switches it off
    (`enabled: false`) reads the same as one that runs; that is accepted here
    as upstream's spelling, which upstream re-parses after its own splice.
    """

    from dagster_dex.declarations import _test_names

    for model in document.get("models") or []:
        if not isinstance(model, dict):
            continue
        for entry in [model, *(model.get("columns") or [])]:
            if not isinstance(entry, dict):
                continue
            tests = [*(entry.pop("tests", None) or []), *(entry.pop("data_tests", None) or [])]
            names = [name for name, _payload in _test_names(tests, "the fixture", [])]
            if names:
                entry["tests"] = names
    return document


#: The one key `COMMENTED_FOR_SCHEMA_DRIFT` declares: `date`'s `unique`.
SCHEMA_DRIFT_KEYS = {("dim_date", ("date",))}


#: (code, column, the finding's data, the comments the splice replaces, what
#: the column's entry must show afterwards). Measured at 1.15.1 and 1.15.2
#: before this was written down, and at 1.8.0 and 1.9.2 for the other arm,
#: where every case is advisory. The drop of `date`, whose entry spans
#: several lines (#142), was measured at 1.10.0, 1.15.1, 1.15.2 and 1.16.4,
#: and at 1.8.0 and 1.9.2 for the other arm.
SCHEMA_SPLICES = [
    pytest.param("column_added", "fiscal_week", {"data_type": "INTEGER"}, [], "present", id="added"),
    pytest.param("column_dropped", "fiscal_year", {}, ["# last column"], "absent", id="dropped"),
    pytest.param(
        "column_dropped",
        "date",
        {},
        ["# the grain", "# never empty"],
        "absent",
        id="dropped-several-lines",
    ),
    pytest.param(
        "nullability_changed",
        "is_weekend",
        {"nullable_after": True},
        ["# flow list"],
        "nullable",
        id="nullable-flow-list",
    ),
    pytest.param(
        "nullability_changed",
        "date",
        {"nullable_after": True},
        ["# never empty"],
        "nullable",
        id="nullable-block-list",
    ),
    pytest.param(
        "nullability_changed",
        "fiscal_year",
        {"nullable_after": False},
        [],
        "not-null",
        id="not-null",
    ),
]


class TestASchemaEditLosesOnlyTheCommentsOnTheLinesItReplaces:
    """#88's falsifier, for the three schema codes upstream splices.

    The class above shows the splice with an insertion, which loses nothing, so
    it cannot tell a splice from a reprint that happened to keep the comments.
    An edit that REPLACES bytes can: it must lose exactly the comments on the
    lines it replaces and keep every other one, in order.

    Two arms by installed engine minor and no skip, as above. From 1.10.0 each
    code reaches `maintain/declare.py` and is spliced. Below it the same finding
    with no profiled baseline is advisory and produces no edit, so the file must
    come back unchanged, which is also what the drill could and could not show.
    """

    @pytest.mark.parametrize(("code", "column", "data", "expected", "landed"), SCHEMA_SPLICES)
    def test_the_only_comments_lost_are_the_ones_on_the_replaced_lines(
        self, tmp_path, code, column, data, expected, landed
    ):
        import importlib.metadata as md

        import yaml

        from dagster_dex.declarations import parse_declarations

        proposals, after = _reconcile_and_apply(
            tmp_path, COMMENTED_FOR_SCHEMA_DRIFT, _schema_finding(code, column, **data)
        )
        comments = re.findall(r"#[^\n]*", COMMENTED_FOR_SCHEMA_DRIFT)
        lost = [comment for comment in comments if comment not in after]
        engine = md.version("exmergo-dex-core")

        if _engine_minor() >= SPLICE_FROM:
            assert after != COMMENTED_FOR_SCHEMA_DRIFT, (
                f"dex-core {engine} splices {code} into a declaration since 1.10.0, "
                "yet applying the reconcile plan left the file unchanged"
            )
            assert lost == expected, (
                f"dex-core {engine}: {code} on {column} should lose exactly {expected}, "
                f"the comments on the lines it replaces, and lost {lost}:\n{after}"
            )
            entry = _column_entry(after, column)
            assert LANDED[landed](entry), (
                f"dex-core {engine}: {code} on {column} lost the right comments, but "
                f"the edit did not land: {column}'s entry should be {landed!r} and "
                f"reads {entry!r}:\n{after}"
            )
            # Every line the edit did not replace is still there, in order; `in`
            # on an iterator is the order check. The replaced lines are the ones
            # carrying an expected loss and, for a dropped column, its whole
            # entry as `_column_entry` reads it off the original (#142). Taking
            # only the lines with a comment worked for `fiscal_year`, whose
            # entry is one line, and failed for `date`, whose `- name:` line
            # carries none. Lines are compared as text, which is exact while no
            # line of a dropped entry repeats elsewhere in the fixture.
            replaced = {
                line
                for line in COMMENTED_FOR_SCHEMA_DRIFT.splitlines()
                if any(comment in line for comment in expected)
            }
            if code == "column_dropped":
                replaced.update(_column_entry(COMMENTED_FOR_SCHEMA_DRIFT, column))
            remaining = iter(after.splitlines())
            for line in COMMENTED_FOR_SCHEMA_DRIFT.splitlines():
                if line in replaced:
                    continue
                assert line in remaining, f"the original line {line!r} is gone or reordered:\n{after}"
            # Read back as this package reads it (#143), as the class above
            # does: the spliced file parses with no note and declares the keys
            # the original did, less any on a dropped column.
            keys, _joins, notes = parse_declarations({"declarations/dim_date.yml": after})
            read = {(k.model, k.columns) for k in keys}
            kept = {
                key for key in SCHEMA_DRIFT_KEYS if not (code == "column_dropped" and column in key[1])
            }
            assert notes == [], (
                f"dex-core {engine}: {code} on {column} reads back with notes {notes}:\n{after}"
            )
            assert read == kept, (
                f"dex-core {engine}: {code} on {column} reads back keys {sorted(read)} "
                f"where {sorted(kept)} were declared:\n{after}"
            )
            # `parse_declarations` reads no column list, so the columns and
            # their `not_null` are read off the parsed document, compared whole
            # with the original's plus the one change. From 1.10.0 the engine
            # re-parses its own splice and refuses one whose columns or tests
            # disagree with the edit, so this is a backstop behind that check;
            # the notes and keys above are this package's own reader.
            parsed = _normalised(yaml.safe_load(after))
            wanted = _normalised(_as_landed(column, landed))
            assert parsed == wanted, (
                f"dex-core {engine}: {code} on {column} reads right as lines, but the "
                f"parsed document is {parsed!r} where {wanted!r} was wanted:\n{after}"
            )
        else:
            assert after == COMMENTED_FOR_SCHEMA_DRIFT, (
                f"dex-core {engine} predates the splice, where {code} with no profiled "
                f"baseline is advisory and writes nothing, yet the file changed:\n{after}"
            )
            assert [p.kind for p in proposals] == ["advisory"], proposals
            assert "no profiled baseline" in proposals[0].action, proposals[0].action


def _snowflake_finding(axis, code, column, **data):
    """A finding on `dim_date` as Snowflake names an unquoted table: folded to
    upper case, while the project declares it in a lower-case file (#141)."""

    from exmergo_dex_core.maintain.drift import DriftFinding

    return DriftFinding(
        axis=axis,
        code=code,
        identifier="WAREHOUSE.ANALYTICS.DIM_DATE",
        column=column,
        detail=f"{code} on {column}",
        data=data,
    )


class TestAnUpperCaseTableStoresAPlanForItsLowerCaseDeclaration:
    """#141's done-when: a reconcile over `declarations/dim_date.yml`, fed
    findings on `DIM_DATE`, stores a plan that applies to that file.

    Placement used the table's spelling verbatim and named
    `declarations/DIM_DATE.yml`, which the view does not hold, so every finding
    on the table came back advisory and no plan was stored. Both tests below go
    red on that placement at every engine they reach the write path at.
    """

    def test_a_lost_key_on_the_table_stores_a_plan_at_every_engine(self, tmp_path):
        """The grain finding reaches the write path below 1.10.0 too, so this is
        the pin the demonstrated engine runs.

        The column is spelled as the declaration spells it. Whether a finding's
        `IS_WEEKEND` matches `- name: is_weekend` is the engine's comparison
        rather than placement's, and for a test edit no engine in the published
        range makes it.
        """

        from dagster_dex.declarations import parse_declarations

        proposals, after = _reconcile_and_apply(
            tmp_path,
            COMMENTED_DECLARATION,
            _snowflake_finding("grain", "key_lost_uniqueness", "is_weekend"),
        )

        assert after != COMMENTED_DECLARATION, f"no plan was stored for DIM_DATE: {proposals!r}"
        keys, _joins, _notes = parse_declarations({"declarations/dim_date.yml": after})
        assert ("dim_date", ("is_weekend",)) in {(k.model, k.columns) for k in keys}, after

    def test_its_drift_stores_a_plan_from_the_splicing_engine_and_is_advisory_before_it(self, tmp_path):
        """The three codes #141 was filed with, on this fixture's columns and in
        Snowflake's case.

        From 1.10.0 the added column is spliced into `dim_date.yml`, and no
        proposal names the upper-case file. What the drop and the nullability
        change do is the engine's column comparison and is not asserted: the
        drop matches case-blind from 1.15.2 and is advisory before it, and the
        nullability change is advisory throughout. Below 1.10.0 a schema finding
        with no profiled baseline is advisory whatever the placement, so the
        file must come back unchanged.
        """

        import importlib.metadata as md

        proposals, after = _reconcile_and_apply(
            tmp_path,
            COMMENTED_FOR_SCHEMA_DRIFT,
            _snowflake_finding("schema", "column_added", "FISCAL_WEEK", data_type="INTEGER"),
            _snowflake_finding("schema", "column_dropped", "IS_WEEKEND"),
            _snowflake_finding("schema", "nullability_changed", "DATE", nullable_after=True),
        )
        engine = md.version("exmergo-dex-core")

        if _engine_minor() >= SPLICE_FROM:
            assert _column_entry(after, "FISCAL_WEEK") is not None, (
                f"dex-core {engine} splices a declaration since 1.10.0, yet no plan "
                f"declaring FISCAL_WEEK was stored for DIM_DATE: {proposals!r}\n{after}"
            )
            named = [p.action for p in proposals if "DIM_DATE.yml" in p.action]
            assert named == [], named
        else:
            assert after == COMMENTED_FOR_SCHEMA_DRIFT, (
                f"dex-core {engine} predates the splice, yet the file changed:\n{after}"
            )
            assert {p.kind for p in proposals} == {"advisory"}, proposals
            assert all("no profiled baseline" in p.action for p in proposals), proposals


#: A declaration with no test list anywhere in it. dex-core 1.12.7 gives such
#: a column `data_tests:` where 1.12.6 gave it `tests:` (exmergo/dex PR 513):
#: with no list in the file to follow, upstream's `prevailing_test_key` falls
#: back to dbt's current key.
NO_TEST_LIST = """version: 2
models:
  - name: dim_date
    columns:
      - name: date
      - name: is_weekend
"""


#: A declaration whose one list is spelled `data_tests:`, beside a column with
#: none. From 1.10.0 reconcile follows the file's spelling, so a key added to
#: `is_weekend` is a `data_tests:` list whatever upstream's default; before
#: 1.10.0 it is a `tests:` list, and `date`'s key is still a `data_tests:`
#: one. So at every engine the parser has a `data_tests:` list to read back,
#: and this fixture, unlike the one above, does not lean on the default.
DATA_TESTS_SPELLED = """version: 2
models:
  - name: dim_date
    columns:
      - name: date
        data_tests:
          - unique
      - name: is_weekend
"""

#: (declaration, the column reconcile adds `unique` to, the keys read back).
ROUND_TRIPS = [
    pytest.param(NO_TEST_LIST, "date", [("dim_date", "date")], id="no-test-list"),
    pytest.param(
        DATA_TESTS_SPELLED,
        "is_weekend",
        [("dim_date", "date"), ("dim_date", "is_weekend")],
        id="spelled-data-tests",
    ),
]


#: The engine minor `maintain.declare` arrived in: absent at 1.9.2, the last
#: 1.9 release, and present at 1.10.0, the release `SPLICE_FROM` names for
#: the splice. Kept apart because they are two facts that happen to share a
#: release, and released versions do not change.
DECLARE_FROM = (1, 10)


def _read_back(tmp_path):
    """The declared keys dex reads from the directory as it now stands, and any
    note besides the two every reduction of `FACTORY_ASSETS` carries: the
    `manifest_stale` one, and since #179 the one naming `dim_date` as a model
    with no relation, since that fake asset names no table.

    Through `definitions()`, the layer dex reads, rather than the parser that
    feeds it. And through a FRESH instance: one instance lives for one command
    and memoizes what it read (`DagsterProject`'s docstring), so the instance
    that made the edit still answers from before it.
    """

    definitions = project_from_context(
        _context(assets=f"{__name__}:FACTORY_ASSETS", declarations=str(tmp_path / "declarations"))
    ).definitions()
    keys = sorted((k.model, k.column) for k in definitions.declared_keys)
    carried = ("manifest_stale", "name no warehouse relation")
    return keys, [n for n in definitions.notes if not any(c in n for c in carried)]


def _declaration_edits():
    """dex-core's reconcile accumulator, or a skip on an engine that predates it.

    The engine's version decides the skip, not a failed import. That is why
    this is not `pytest.importorskip`, which skips on any `ModuleNotFoundError`:
    importing `maintain.declare` needs `sqlglot`, so a run without it would
    skip at 1.12.7 while the reconcile tests beside this one error, and a
    release that moved the module would skip rather than go red. From 1.10.0
    a failed import is a failure.
    """

    import importlib.metadata as md

    if _engine_minor() < DECLARE_FROM:
        pytest.skip(
            f"exmergo-dex-core {md.version('exmergo-dex-core')} predates "
            f"maintain.declare, which arrived in {DECLARE_FROM[0]}.{DECLARE_FROM[1]}.0"
        )
    from exmergo_dex_core.maintain.declare import DeclarationEdits

    return DeclarationEdits


class TestTheKeyReconcileWritesIsAKeyThisPackageReads:
    """#115: a key `maintain reconcile` proposed in the `data_tests` spelling
    was written, applied, and then read as nothing, with no note.

    The class above did not catch it because its declaration already carries
    a `tests:` list, which every engine follows. The declarations here have no
    list, or a `data_tests:` one. Neither test pins which key dex-core writes:
    that spelling is upstream's, and the claim here is only that whatever it
    writes, dex reads back.

    **Two depths, and only the shallow one skips.** The first drives
    `DeclarationEdits` directly, the accumulator that picks the key and the
    seam the issue's reproduction names. The second goes through
    `reconcile.build`, `plans.plan` and `plans.apply` into this format's own
    `write_edits`, all of which exist at every engine in the range, so `suite`
    at the demonstrated pin still asserts the round trip instead of reading
    green over a skip - the argument the class above makes for itself.
    """

    @pytest.mark.parametrize(("declaration", "column", "expected"), ROUND_TRIPS)
    def test_the_key_declaration_edits_stages_is_read_back(
        self, tmp_path, declaration, column, expected
    ):
        declaration_edits = _declaration_edits()
        project = _editable(tmp_path, {"dim_date.yml": declaration})

        edits = declaration_edits(project.load(), project)
        warning = edits.want_tests(edits.resolve("dim_date"), column, add=("unique",))
        assert warning is None, warning
        (edit,) = edits.edits()
        assert edit.path == "declarations/dim_date.yml", edit.path

        # Staged, not applied: write it where it would land, then read it back.
        (tmp_path / edit.path).write_text(edit.new_content, encoding="utf-8", newline="\n")
        assert _read_back(tmp_path) == (expected, []), edit.new_content

    @pytest.mark.parametrize(("declaration", "column", "expected"), ROUND_TRIPS)
    def test_the_key_a_reconcile_applies_is_read_back_at_every_engine(
        self, tmp_path, declaration, column, expected
    ):
        after = _apply_a_unique_test(tmp_path, declaration, column=column)
        assert _read_back(tmp_path) == (expected, []), after


# --- #179: the format names each model's table ------------------------------


def _placed(*models: tuple[str, str | None]) -> DagsterProject:
    return DagsterProject(
        [ProjectModel(name=name, relation=relation) for name, relation in models],
        name="demo_project",
    )


def _unplaced_notes(definitions) -> list[str]:
    return [n for n in definitions.notes if "name no warehouse relation" in n]


class TestEachModelNamesItsRelation:
    """`model_relations` is the map `maintain verify` places a model with.
    Empty, it judged nothing and still said its checks ran (#179)."""

    def test_a_model_that_names_its_table_is_mapped_to_it(self):
        definitions = to_project_definitions(
            _placed(("dim_date", "analytics.dim_date"), ("fact_orders", "analytics.orders_v2"))
            .declarations()
        )
        assert definitions.model_relations == {
            "dim_date": "analytics.dim_date",
            "fact_orders": "analytics.orders_v2",
        }

    def test_a_model_that_names_none_is_absent_and_named_in_a_note(self):
        """The loud arm, asserted on the definitions dex reads rather than on
        the function that writes the note (AGENTS.md, *Sharp edges*)."""

        definitions = to_project_definitions(
            _placed(("dim_date", "analytics.dim_date"), ("fact_orders", None), ("dim_store", None))
            .declarations()
        )
        assert definitions.model_relations == {"dim_date": "analytics.dim_date"}
        (note,) = _unplaced_notes(definitions)
        assert note.startswith("2 built model(s)"), note
        assert note.endswith("project option"), note
        assert "dim_store, fact_orders." in note, note

    def test_no_note_when_every_model_names_its_table(self):
        """The quiet arm. A note claiming a gap that is not there is the same
        defect as silence about one that is, pointing the other way."""

        definitions = to_project_definitions(
            _placed(("dim_date", "analytics.dim_date")).declarations()
        )
        assert _unplaced_notes(definitions) == []

    def test_built_relation_names_stay_the_model_names(self):
        """Upstream's contract requires `built_relation_names` to contain the
        transform layer's models, so a table name that differs from its
        model's name must not replace it there."""

        project = _placed(("fact_orders", "analytics.orders_v2"))
        definitions = to_project_definitions(project.declarations())
        assert definitions.built_relation_names == ["fact_orders"]
        assert to_transform_layer(project.declarations()).models == ["fact_orders"]


def _metadata_asset(name: str, *, table: str | None = None, deps: tuple[str, ...] = ()):
    key = _FactoryKey(name)
    return _FactoryDefinition(
        [key],
        deps={key: [_FactoryKey(dep) for dep in deps]},
        metadata={key: {"dagster/table_name": table}} if table else {},
    )


#: The issue's three assets, each naming its table the way Dagster does.
PLACED_ASSETS = [
    _metadata_asset("dim_date", table="analytics.dim_date"),
    _metadata_asset("dim_store", table="analytics.dim_store"),
    _metadata_asset("fact_orders", table="analytics.fact_orders", deps=("dim_date", "dim_store")),
]

#: The same graph with two of the three wrong: `dim_store`'s metadata names a
#: table the warehouse does not have, and `fact_orders` names none at all.
MISPLACED_ASSETS = [
    _metadata_asset("dim_date", table="analytics.dim_date"),
    _metadata_asset("dim_store", table="analytics.dim_store_v0"),
    _metadata_asset("fact_orders", deps=("dim_date", "dim_store")),
]

#: What corrects MISPLACED_ASSETS, written as `.dex/config.yml` would carry it.
CORRECTIONS = {"dim_store": "analytics.dim_store", "fact_orders": "analytics.fact_orders"}


class TestTheRelationsOption:
    """Option C through the factory: metadata first, `relations` over it per
    model, beside both `assets` and `artifact` (#179, comment 6715765837)."""

    def test_the_metadata_reaches_model_relations(self):
        project = project_from_context(_context(assets=f"{__name__}:PLACED_ASSETS"))
        assert project.definitions().model_relations == {
            "dim_date": "analytics.dim_date",
            "dim_store": "analytics.dim_store",
            "fact_orders": "analytics.fact_orders",
        }

    def test_the_option_wins_over_the_metadata_and_fills_what_it_lacks(self):
        project = project_from_context(
            _context(assets=f"{__name__}:MISPLACED_ASSETS", relations=CORRECTIONS)
        )
        definitions = project.definitions()
        assert definitions.model_relations == {
            "dim_date": "analytics.dim_date",
            "dim_store": "analytics.dim_store",
            "fact_orders": "analytics.fact_orders",
        }
        assert _unplaced_notes(definitions) == []

    def test_the_option_reaches_dex_as_written(self):
        """Asserted on the map dex reads, not on the model that feeds it
        (#182's cold review): a fold on the way into `model_relations` would
        leave every model-level test green."""

        definitions = project_from_context(
            _context(
                assets=f"{__name__}:PLACED_ASSETS",
                relations={"dim_date": "ANALYTICS.Dim_Date"},
            )
        ).definitions()
        assert definitions.model_relations["dim_date"] == "ANALYTICS.Dim_Date"

    def test_without_the_option_the_unplaced_model_is_named(self):
        definitions = project_from_context(
            _context(assets=f"{__name__}:MISPLACED_ASSETS")
        ).definitions()
        assert definitions.model_relations == {
            "dim_date": "analytics.dim_date",
            "dim_store": "analytics.dim_store_v0",
        }
        (note,) = _unplaced_notes(definitions)
        assert "fact_orders." in note, note

    def test_it_reaches_the_write_tier_too(self, tmp_path):
        from dagster_dex.dex import EditableDexProject

        project = project_from_context(
            _context(
                assets=f"{__name__}:MISPLACED_ASSETS",
                declarations=str(tmp_path),
                relations=CORRECTIONS,
            )
        )
        assert isinstance(project, EditableDexProject)
        assert project.definitions().model_relations["fact_orders"] == "analytics.fact_orders"

    @pytest.mark.parametrize("with_directory", [False, True], ids=["artifact", "artifact+declarations"])
    def test_it_corrects_an_artifact_without_rewriting_it(self, tmp_path, with_directory):
        """Admitted beside `artifact`, unlike `name`, `semantics` and `sources`:
        the artifact wrote down what the metadata named when it was reduced,
        and this is the engine side's correction of it."""

        path = _write_artifact(
            tmp_path,
            models=[
                ProjectModel(name="dim_date", relation="analytics.dim_date_old"),
                ProjectModel(name="fact_orders"),
            ],
        )
        options = {"artifact": str(path), "relations": {"dim_date": "analytics.dim_date"}}
        if with_directory:
            (tmp_path / "declarations").mkdir()
            options["declarations"] = str(tmp_path / "declarations")
        written = path.read_text(encoding="utf-8")

        definitions = project_from_context(_context(**options)).definitions()

        assert definitions.model_relations == {"dim_date": "analytics.dim_date"}
        (note,) = _unplaced_notes(definitions)
        assert "fact_orders." in note, note
        assert path.read_text(encoding="utf-8") == written

    def test_an_artifact_alone_keeps_the_relations_it_carries(self, tmp_path):
        """The quiet arm of the test above."""

        path = _write_artifact(
            tmp_path, models=[ProjectModel(name="dim_date", relation="analytics.dim_date")]
        )
        definitions = project_from_context(_context(artifact=str(path))).definitions()
        assert definitions.model_relations == {"dim_date": "analytics.dim_date"}

    @pytest.mark.parametrize("source", ["assets", "artifact"])
    def test_a_model_the_project_does_not_build_is_refused_by_name(self, tmp_path, source):
        """Refused rather than noted: a correction with nothing to apply to
        reads exactly like one that was applied, and a typo in a committed
        file is the likeliest way to write one."""

        options = (
            {"assets": f"{__name__}:PLACED_ASSETS"}
            if source == "assets"
            else {"artifact": str(_write_artifact(tmp_path))}
        )
        with pytest.raises(ValueError, match="does not build: dim_dat\\b"):
            project_from_context(_context(relations={"dim_dat": "analytics.dim_date"}, **options))

    @pytest.mark.parametrize(
        ("value", "match"),
        [
            pytest.param(["dim_date"], "must map model names", id="a-list"),
            pytest.param(None, "must map model names", id="written-empty"),
            pytest.param({"dim_date": 7}, "written as text; it does not for: dim_date", id="not-text"),
            pytest.param({"dim_date": ""}, "empty or blank relation", id="empty-text"),
            pytest.param({"dim_date": "  "}, "empty or blank relation", id="blank-text"),
        ],
    )
    def test_a_value_it_cannot_read_is_refused(self, value, match):
        with pytest.raises(ValueError, match=match):
            project_from_context(
                _context(assets=f"{__name__}:PLACED_ASSETS", relations=value)
            )


# --- #179's reproduction: maintain verify on a local DuckDB warehouse ---------

#: The first engine whose `maintain verify` reads `model_relations` through
#: the project format seam for a format that is not dbt. Measured on this
#: reproduction (#179): 1.9.2 to 1.12.4 refuse this format ("maintain verify
#: needs a dbt project") and 1.12.5 judges it. A fact about released
#: versions, which is why it may be written down.
VERIFY_SEAM_FROM = (1, 12, 5)

#: The issue's declarations, verbatim: one single-column key, one composite
#: key, and two joins to the same parent.
VERIFY_DECLARATIONS = {
    "dim_date.yml": """\
models:
  - name: dim_date
    columns:
      - name: date_key
        tests: [unique, not_null]
""",
    "dim_store.yml": """\
models:
  - name: dim_store
    tests:
      - unique_combination_of_columns:
          combination_of_columns: [region, store_code]
""",
    "fact_orders.yml": """\
models:
  - name: fact_orders
    columns:
      - name: order_id
        tests: [unique, not_null]
      - name: order_date_key
        tests:
          - relationships: {to: "ref('dim_date')", field: date_key}
      - name: ship_date_key
        tests:
          - relationships: {to: "ref('dim_date')", field: date_key}
""",
}

#: The clean arm: every declaration holds. `store_code` alone repeats across
#: regions, so only the declared combination is unique.
CLEAN_WAREHOUSE = [
    "CREATE SCHEMA analytics",
    "CREATE TABLE analytics.dim_date AS SELECT i AS date_key FROM range(1, 91) t(i)",
    "CREATE TABLE analytics.dim_store AS SELECT CASE WHEN i % 2 = 0 THEN 'east' ELSE 'west' END "
    "AS region, i // 2 AS store_code FROM range(0, 20) t(i)",
    "CREATE TABLE analytics.fact_orders AS SELECT i AS order_id, 1 + (i % 90) AS order_date_key, "
    "1 + ((i + 3) % 90) AS ship_date_key FROM range(1, 401) t(i)",
]

#: The violated arm: one break per declaration kind, as the issue plants them.
VIOLATIONS = [
    "INSERT INTO analytics.fact_orders SELECT * FROM analytics.fact_orders WHERE order_id = 7",
    "INSERT INTO analytics.dim_store VALUES ('east', 0)",
    "UPDATE analytics.fact_orders SET ship_date_key = 999 WHERE order_id = 11",
]

#: What verify must report on the violated arm about the declared keys, on
#: every engine that judges this format. The third violation, the orphan on
#: `ship_date_key`, is a declared join rather than a key, and whether verify
#: reports it depends on the engine: see `PLANTED_ORPHAN`.
BOTH_BROKEN_KEYS = [
    ("grain_broken", "dim_store", ("region", "store_code"), "unique_test_composite"),
    ("grain_broken", "fact_orders", ("order_id",), "unique_test"),
]

#: The planted orphan as verify reports it, on an engine that judges a
#: format's declared foreign keys. Until exmergo/dex@0c13c3f (exmergo/dex
#: pull request 1217) verify judged a declared join only through dbt's own
#: `relationships` test results, so on this format it measured no join and
#: the orphan went unreported: dex-core's gap, outside #179's scope. That
#: commit measures each declared foreign key against its parent and reports a
#: child value the parent lacks as `foreign_key_orphans`, recording every key
#: under the result's `foreign_key_coverage`. Which side an engine is on is
#: read off that field (`_judges_declared_foreign_keys`), and a release at or
#: above `FOREIGN_KEY_COVERAGE_FROM` is refused the old side.
PLANTED_ORPHAN = ("foreign_key_orphans", "fact_orders", (), "relationships")

#: The first release whose verify judges a format's declared foreign keys:
#: `v1.18.0` is the earliest tag that contains exmergo/dex@0c13c3f (the
#: first line of `git tag --contains 0c13c3f --sort=v:refname` in the
#: upstream repository; `v1.17.9` does not contain it). A fact about upstream's
#: release history, which is why it may be written down: released versions
#: do not change. It does not move what the `[dex]` extra admits, only what
#: this test expects of a release.
FOREIGN_KEY_COVERAGE_FROM = (1, 18, 0)


def _released(version: str) -> tuple[int, int, int] | None:
    """The release `version` names, or `None` for any other build.

    A development build of upstream `main` (`1.17.10.dev3+g...`) names no
    release: before `v1.18.0` was tagged, an install from `main` reported a
    development version on both sides of exmergo/dex@0c13c3f, so the version
    cannot say which side such a build is on.

    Only a bare `X.Y.Z` counts. Any other shape - a pre-release, a
    post-release, a local build - is read as no release and so is probe-only,
    which fails open; upstream has published none since its `0.1.0` alphas.
    """

    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def _judges_declared_foreign_keys(result, version: str) -> bool:
    """Whether the installed engine's verify result type carries
    `foreign_key_coverage`, the record list exmergo/dex@0c13c3f added beside
    the `foreign_key_orphans` finding, with `version` the installed
    `exmergo-dex-core`.

    Read off the result's model, not its value: the field is declared whether
    or not the axis ran. On a release, three mismatches are red rather than
    quiet. A field
    renamed upstream expects no orphan where the engine reports one, and a
    check dropped with the field kept expects one where none comes. An engine
    dropping both, as a revert would, would read the old arm green, so a
    release at or above `FOREIGN_KEY_COVERAGE_FROM` whose result lacks the
    field fails here instead, the way `GRAIN_COVERAGE_FROM` refuses the note
    path in `dex.py`.

    Below the floor, and on a build that names no release (`_released`), the
    field alone decides. So on an install from upstream `main` a revert of
    both still reads the old arm green; only a release is held to the floor.
    """

    judges = "foreign_key_coverage" in type(result).model_fields
    release = _released(version)
    if not judges and release is not None and release >= FOREIGN_KEY_COVERAGE_FROM:
        floor = ".".join(str(part) for part in FOREIGN_KEY_COVERAGE_FROM)
        pytest.fail(
            f"exmergo-dex-core {version} returned a verify result without "
            f"foreign_key_coverage, which every release carries from {floor}. "
            f"Either FOREIGN_KEY_COVERAGE_FROM is stale, or the engine has lost the "
            f"declared-foreign-key axis and the planted orphan with it."
        )
    return judges


def _expected_on_the_violated_arm(verified) -> list:
    if verified.judges_foreign_keys:
        return sorted([*BOTH_BROKEN_KEYS, PLANTED_ORPHAN])
    return BOTH_BROKEN_KEYS


def _coverage_by_column(verified) -> dict:
    """`foreign_key_coverage` as {child column: status}, for the two joins."""

    return {
        record["column"]: record["status"]
        for record in verified.foreign_key_coverage or ()
        if record.get("model") == "fact_orders"
    }


class _Verified(NamedTuple):
    findings: list
    warnings: list
    judges_foreign_keys: bool
    foreign_key_coverage: list | None


def _engine_version() -> tuple[int, ...]:
    import importlib.metadata as md

    return tuple(int(part) for part in re.findall(r"\d+", md.version("exmergo-dex-core"))[:3])


def _verify(tmp_path, *, violated: bool, assets: str, **options):
    """`maintain verify` over the issue's reproduction: (code, model,
    columns, source) per finding, its warnings, whether the engine judges a
    format's declared foreign keys, and the records it kept for them.

    **The engine's version decides the skip, never a failed import**, the way
    `_declaration_edits` decides its own: below 1.12.5 verify cannot judge this
    format at all, so there is nothing to assert. From 1.12.5 a missing
    `duckdb` or a moved import is a failure, so a cell that forgot to install
    the warehouse goes red instead of reading green over a skip.
    """

    import importlib.metadata as md

    if _engine_version() < VERIFY_SEAM_FROM:
        pytest.skip(
            f"exmergo-dex-core {md.version('exmergo-dex-core')} predates maintain verify "
            f"reading this format, which it does from "
            f"{'.'.join(str(part) for part in VERIFY_SEAM_FROM)}"
        )

    import duckdb
    import yaml
    from exmergo_dex_core import DexEngine

    declarations = tmp_path / "declarations"
    declarations.mkdir()
    for name, text in VERIFY_DECLARATIONS.items():
        (declarations / name).write_text(text, encoding="utf-8")

    warehouse = tmp_path / "warehouse.duckdb"
    connection = duckdb.connect(str(warehouse))
    try:
        for statement in CLEAN_WAREHOUSE + (VIOLATIONS if violated else []):
            connection.execute(statement)
    finally:
        connection.close()

    (tmp_path / ".dex").mkdir()
    config = {
        "connector": "duckdb",
        "duckdb": {"path": str(warehouse)},
        "project": {
            "format": "dagster",
            "options": {
                "assets": f"{__name__}:{assets}",
                "declarations": str(declarations),
                **options,
            },
        },
    }
    (tmp_path / ".dex" / "config.yml").write_text(yaml.safe_dump(config), encoding="utf-8")

    with DexEngine.from_repo(str(tmp_path)) as engine:
        result = engine.verify()
    findings = sorted(
        (f.code, f.identifier, tuple(f.data.get("columns") or ()), f.data.get("source"))
        for f in result.findings
    )
    judges = _judges_declared_foreign_keys(result, md.version("exmergo-dex-core"))
    coverage = result.foreign_key_coverage if judges else None
    return _Verified(findings, list(result.warnings), judges, coverage)


class TestVerifyJudgesTheDeclaredKeys:
    """#179's *How we would know it worked*, on the reproduction it sets out:
    local DuckDB, nothing billed. Red at `bc7fa2e` on every arm but the clean
    one, which read zero findings there as it does here; the others read zero
    findings or refused the `relations` option."""

    def test_the_violated_arm_reports_both_broken_keys_and_nothing_else(self, tmp_path):
        """Both broken keys, and the orphan exactly where the engine judges a
        declared join: two arms by capability, and no skip."""

        verified = _verify(tmp_path, violated=True, assets="PLACED_ASSETS")
        assert verified.findings == _expected_on_the_violated_arm(verified)
        if verified.judges_foreign_keys:
            assert _coverage_by_column(verified) == {
                "order_date_key": "satisfied",
                "ship_date_key": "contradicted",
            }, verified.foreign_key_coverage

    def test_the_clean_arm_reports_nothing(self, tmp_path):
        """The quiet arm. Without it the test above is equally consistent with
        verify reporting every declared key whatever the data holds."""

        verified = _verify(tmp_path, violated=False, assets="PLACED_ASSETS")
        assert verified.findings == []
        if verified.judges_foreign_keys:
            # Empty is also what an unjudged join returns, so on an engine
            # that judges joins both are shown measured and held.
            assert _coverage_by_column(verified) == {
                "order_date_key": "satisfied",
                "ship_date_key": "satisfied",
            }, verified.foreign_key_coverage

    def test_the_option_wins_where_it_and_the_metadata_disagree(self, tmp_path):
        """Precedence, end to end: the metadata alone would send verify to a
        table that is not there and leave `fact_orders` unjudged; the option
        corrects both, and verify finds what the placed graph finds."""

        verified = _verify(
            tmp_path, violated=True, assets="MISPLACED_ASSETS", relations=CORRECTIONS
        )
        assert verified.findings == _expected_on_the_violated_arm(verified)
        if verified.judges_foreign_keys:
            # The option places `fact_orders` for the join axis too.
            assert _coverage_by_column(verified) == {
                "order_date_key": "satisfied",
                "ship_date_key": "contradicted",
            }, verified.foreign_key_coverage

    def test_without_the_option_the_gap_is_loud_rather_than_clean(self, tmp_path):
        """No silent drops. The wrong table is reported as missing, and the
        model with no relation is named in verify's own warnings - so the run
        does not read as two clean models."""

        verified = _verify(tmp_path, violated=True, assets="MISPLACED_ASSETS")
        findings, warnings = verified.findings, verified.warnings
        assert [(code, model) for code, model, _, _ in findings] == [("no_relation", "dim_store")]
        named = [w for w in warnings if "name no warehouse relation" in w]
        assert len(named) == 1 and "fact_orders." in named[0], warnings
        if verified.judges_foreign_keys:
            # The same on both sides of exmergo/dex@0c13c3f, by design: the
            # planted orphan is on `fact_orders`, which this arm places in no
            # relation, so its joins are unchecked rather than found by name.
            assert _coverage_by_column(verified) == {
                "order_date_key": "unchecked",
                "ship_date_key": "unchecked",
            }, verified.foreign_key_coverage


class _WithoutTheAxis:
    """A verify result type stripped of `foreign_key_coverage`, as a revert
    of exmergo/dex@0c13c3f would leave it. Only the model's field names are
    read, so no engine needs patching."""

    model_fields: dict = {"findings": None, "warnings": None}


class _WithTheAxis:
    """A verify result type carrying `foreign_key_coverage`, as every release
    from `FOREIGN_KEY_COVERAGE_FROM` does."""

    model_fields: dict = {"findings": None, "warnings": None, "foreign_key_coverage": None}


class TestTheOrphanArmHasAFloor:
    """The floor, both arms. No installed engine lacks the field at or above
    it, so without these the refusal is a branch nothing runs."""

    def test_a_release_at_the_floor_without_the_axis_is_refused(self):
        floor = ".".join(str(part) for part in FOREIGN_KEY_COVERAGE_FROM)
        for version in (floor, "1.18.3", "1.19.0"):
            with pytest.raises(pytest.fail.Exception, match="FOREIGN_KEY_COVERAGE_FROM is stale"):
                _judges_declared_foreign_keys(_WithoutTheAxis(), version)

    def test_below_the_floor_and_on_a_development_build_the_field_decides(self):
        for version in ("1.17.9", "1.12.5", "1.17.10.dev3+g0c13c3f", "1.18.1.dev5+gf111e1a"):
            assert _judges_declared_foreign_keys(_WithoutTheAxis(), version) is False

    def test_the_axis_present_is_judged_on_every_build(self):
        for version in ("1.17.9", "1.18.0", "1.17.10.dev3+g0c13c3f"):
            assert _judges_declared_foreign_keys(_WithTheAxis(), version) is True


# --- This package's reader, held to exmergo-dex-core's (#258) ------------------
#
# `parse_declarations` is ruled to read what exmergo-dex-core's schema-YAML
# reader reads (#119's decision, comment 6111827335), except where a ruling
# keeps a difference (#250, ruling 3.1). Each case is one declaration file,
# read by both: by `parse_declarations`, and by
# `exmergo_dex_core.dbt_project.definitions` on a dbt project holding that
# file. They are compared by their keys, each as `_key_identity` makes it, and
# by their joins. Notes are not compared, since the reader gives none (#250,
# ruling 6.4).
#
# One case per behaviour on the kept list in `registries/dbt-spelling.yml`
# that yields a key or a join, drawn from #131's `six.py` where a case of it
# covers the behaviour (#250, ruling 5.3), and one for each difference a
# ruling keeps. The kept spellings `parse_source_declarations` and
# `parse_semantics` read yield neither a key nor a join, so ruling 6.4's
# comparison has nothing to compare on them.
#
# A case a ruling keeps different carries a `_Kept`: the ruling it cites, and
# the difference it keeps. Red both ways (ruling 6.4): a difference no mark
# covers is red, and so is a marked case that reads the same, or reads another
# difference. Either means the reader moved, and the case is put to the owner
# again under ruling 3.1.
#
# The reference is the reader as it reads now (#250, ruling 6.7). The check
# runs at `PARITY_FROM` and every later version, which a build of exmergo/dex's
# `main` reports itself as, and skips older releases, whose reader reads
# several of these cases otherwise. The version decides the skip, never a
# failed import, as `_verify` decides its own.

#: The release the marks below were read at: the newest the `[dex]` extra's
#: range admitted on 2026-12-09, as `scripts/resolve_engine_range.py` printed it. A
#: newer release needs no move, since the check runs there too. It moves in the
#: change that applies a ruling on a red here.
PARITY_FROM = (1, 19, 4)

#: The rulings that keep a difference, each as its case cites it.
RULED_131_A = (
    "#131's ruling, row (a): an entry with two keys and no string test_name: "
    "is skipped here, while exmergo/dex is asked (comment 6320114414)"
)
RULED_131_B = (
    "#131's ruling, row (b) with one string column: the key is kept here, "
    "while exmergo/dex is asked (comment 6320114414)"
)
RULED_131_D = (
    "#131's ruling, row (d): tests: and data_tests: on one entry are read as "
    "the union here, kept and documented (comment 6320114414)"
)
RULED_3_4 = "#250, ruling 3.4: a versioned ref() is kept, documented (comment 7532146150)"
RULED_3_5 = "#250, ruling 3.5: a package ref() reads no join here (comment 7532146150)"
RULED_5_6 = "#250, ruling 5.6: not_null is kept, documented (comment 7532648506)"


def _key(*columns: str) -> tuple:
    """A key on the case's model, as `_key_identity` makes it."""

    return ("key", *_key_identity(DeclaredKey(model="m", columns=columns)))


def _join(column: str, to_model: str, to_column: str) -> tuple:
    """A join from the case's model, one column to one."""

    return ("join", "m", (column,), to_model, (to_column,))


class _Kept(NamedTuple):
    """A difference a ruling keeps: what only this package reads, and what
    only the reader reads."""

    ruling: str
    ours: tuple = ()
    theirs: tuple = ()


def _ours(text: str) -> collections.Counter:
    keys, joins, _ = parse_declarations({"declarations/m.yml": text})
    return collections.Counter(
        [("key", *_key_identity(key)) for key in keys]
        + [("join", j.from_model, j.from_columns, j.to_model, j.to_columns) for j in joins]
    )


def _theirs(tmp_path: pathlib.Path, text: str) -> collections.Counter:
    from exmergo_dex_core.dbt_project import definitions

    (tmp_path / "dbt_project.yml").write_text(
        'name: parity\nversion: "1.0"\nconfig-version: 2\nmodel-paths: ["models"]\n',
        encoding="utf-8",
    )
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "m.yml").write_text(text, encoding="utf-8")
    read = definitions(tmp_path, tmp_path)
    keys = [DeclaredKey(model=k.model, columns=(k.column,)) for k in read.declared_keys]
    keys += [DeclaredKey(model=k.model, columns=tuple(k.columns)) for k in read.declared_composite_keys]
    return collections.Counter(
        [("key", *_key_identity(key)) for key in keys]
        + [("join", f.model, (f.column,), f.to_model, (f.to_column,)) for f in read.foreign_keys]
    )


def _case(case_id: str, body: str, kept: _Kept | None = None):
    """One declaration file declaring the model `m`, `body` being its entry."""

    text = "version: 2\n\nmodels:\n  - name: m\n" + body.lstrip("\n")
    return pytest.param(text, kept, id=case_id)


PARITY_CASES = [
    # models, name, data_tests on a model, unique_combination_of_columns bare,
    # combination_of_columns: #131's cal_flat_key.
    _case("cal_flat_key", """
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
"""),
    # columns, a column's name, data_tests on a column, unique, relationships,
    # to, field, ref() with one argument: #131's cal_flat_cols.
    _case("cal_flat_cols", """
    columns:
      - name: c
        data_tests:
          - unique
      - name: d
        data_tests:
          - relationships:
              to: ref('customers')
              field: id
"""),
    # arguments, under a composite key: #131's cal_args_key.
    _case("cal_args_key", """
    data_tests:
      - unique_combination_of_columns:
          arguments:
            combination_of_columns: [a, b]
"""),
    # test_name, and arguments under a relationships test: #131's cal_args_cols.
    _case("cal_args_cols", """
    columns:
      - name: c
        data_tests:
          - name: c_is_unique
            test_name: unique
      - name: d
        data_tests:
          - relationships:
              arguments:
                to: ref('customers')
                field: id
"""),
    # tests, dbt's older alias, on a model and on a column. No case of #131's
    # lists tests: alone.
    _case("tests_alias", """
    tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
    columns:
      - name: c
        tests:
          - unique
"""),
    # unique_combination_of_columns under a package prefix, the spelling
    # dbt-utils documents. No case of #131's writes the prefix.
    _case("prefixed_composite", """
    data_tests:
      - dbt_utils.unique_combination_of_columns:
          combination_of_columns: [a, b]
"""),
    # source(): #131's c3_source_flat.
    _case("c3_source_flat", """
    columns:
      - name: d
        data_tests:
          - relationships:
              to: source('s', 't')
              field: id
"""),
    # #131's eight ruled rows that differ.
    _case("a1_combo_and_config", """
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
        config:
          severity: warn
""", _Kept(RULED_131_A, theirs=(_key("a", "b"),))),
    _case("a2_unique_and_config", """
    columns:
      - name: c
        data_tests:
          - unique:
            config:
              where: "c > 0"
""", _Kept(RULED_131_A, theirs=(_key("c"),))),
    _case("a3_rel_and_config", """
    columns:
      - name: d
        data_tests:
          - relationships:
              to: ref('customers')
              field: id
            config:
              severity: warn
""", _Kept(RULED_131_A, theirs=(_join("d", "customers", "id"),))),
    _case("a4_test_name_int", """
    data_tests:
      - name: g
        test_name: 5
        unique_combination_of_columns:
          combination_of_columns: [a, b]
""", _Kept(RULED_131_A, theirs=(_key("a", "b"),))),
    _case("b1_one_col_flat", """
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a]
""", _Kept(RULED_131_B, ours=(_key("a"),))),
    _case("b2_one_col_args", """
    data_tests:
      - unique_combination_of_columns:
          arguments:
            combination_of_columns: [a]
""", _Kept(RULED_131_B, ours=(_key("a"),))),
    _case("d1_col_both_keys", """
    columns:
      - name: c
        tests:
          - unique
        data_tests:
          - relationships:
              to: ref('customers')
              field: id
""", _Kept(RULED_131_D, ours=(_join("c", "customers", "id"),))),
    _case("d2_model_both_keys", """
    tests:
      - row_count_above_zero
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
""", _Kept(RULED_131_D, ours=(_key("a", "b"),))),
    # The ref() forms, rulings 3.4 and 3.5, each spelling dbt documents.
    _case("ref_versioned_v", """
    columns:
      - name: d
        data_tests:
          - relationships:
              arguments:
                to: ref('customers', v=2)
                field: id
""", _Kept(RULED_3_4, theirs=(_join("d", "customers.v2", "id"),))),
    _case("ref_versioned_version", """
    columns:
      - name: d
        data_tests:
          - relationships:
              arguments:
                to: ref('customers', version=2)
                field: id
""", _Kept(RULED_3_4, theirs=(_join("d", "customers.v2", "id"),))),
    _case("ref_package", """
    columns:
      - name: d
        data_tests:
          - relationships:
              arguments:
                to: ref('my_package', 'customers')
                field: id
""", _Kept(RULED_3_5, theirs=(_join("d", "my_package", "id"),))),
    # not_null, ruling 5.6: #131's h1_not_null. The reader reads a key on a
    # column declaring only not_null; this package reads none.
    _case("h1_not_null", """
    columns:
      - name: c
        data_tests:
          - not_null
      - name: d
        data_tests:
          - unique
          - not_null
""", _Kept(RULED_5_6, theirs=(_key("c"),))),
]


# Edge cases (#250, ruling 5.4): the rest of #131's cases, and a
# model-level test_name:, run on this branch and not merged.
PARITY_EDGE_CASES = [
    _case("b3_one_str_one_int", """
    data_tests:
      - unique_combination_of_columns:
          arguments:
            combination_of_columns: [a, 1]
"""),
    _case("b4_two_str_one_int", """
    data_tests:
      - unique_combination_of_columns:
          arguments:
            combination_of_columns: [a, b, 1]
"""),
    _case("c1_bare_flat", """
    columns:
      - name: d
        data_tests:
          - relationships:
              to: customers
              field: id
"""),
    _case("c2_bare_args", """
    columns:
      - name: d
        data_tests:
          - relationships:
              arguments:
                to: customers
                field: id
"""),
    _case("c4_source_args", """
    columns:
      - name: d
        data_tests:
          - relationships:
              arguments:
                to: source('s', 't')
                field: id
"""),
    _case("d3_empty_tests_key", """
    columns:
      - name: c
        tests: []
        data_tests:
          - unique
"""),
    _case("e1_two_combos", """
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
      - unique_combination_of_columns:
          combination_of_columns: [c, d]
"""),
    _case("e2_first_has_none", """
    data_tests:
      - unique_combination_of_columns:
          arguments: {}
      - unique_combination_of_columns:
          combination_of_columns: [c, d]
"""),
    _case("e3_one_combo_twice", """
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
      - unique_combination_of_columns:
          combination_of_columns: [b, a]
"""),
    _case("f1_unique_twice_bare", """
    columns:
      - name: c
        data_tests:
          - unique
          - unique
"""),
    _case("f2_unique_bare_and_named", """
    columns:
      - name: c
        data_tests:
          - unique
          - name: c_is_unique
            test_name: unique
"""),
    _case("f3_unique_under_both_keys", """
    columns:
      - name: c
        tests:
          - unique
        data_tests:
          - unique
"""),
    _case("g1_combo_and_unique", """
    data_tests:
      - unique_combination_of_columns:
          combination_of_columns: [a, b]
    columns:
      - name: c
        data_tests:
          - unique
"""),
    _case("test_name_composite", """
    data_tests:
      - name: k
        test_name: unique_combination_of_columns
        arguments:
          combination_of_columns: [a, b]
"""),
]


class TestTheParserReadsWhatTheReaderReads:
    @pytest.mark.parametrize(("text", "kept"), PARITY_CASES + PARITY_EDGE_CASES)
    def test_a_declaration_reads_the_same_unless_a_ruling_keeps_it(self, tmp_path, text, kept):
        import importlib.metadata as md

        if _engine_version() < PARITY_FROM:
            pytest.skip(
                f"exmergo-dex-core {md.version('exmergo-dex-core')} predates the reader "
                f"the marks were read at, {'.'.join(str(part) for part in PARITY_FROM)} "
                "(#250, ruling 6.7)"
            )
        ours, theirs = _ours(text), _theirs(tmp_path, text)
        difference = (
            tuple(sorted((ours - theirs).elements())),
            tuple(sorted((theirs - ours).elements())),
        )
        expected = ((), ()) if kept is None else (tuple(sorted(kept.ours)), tuple(sorted(kept.theirs)))
        why = (
            "no ruling keeps a difference here"
            if kept is None
            else f"{kept.ruling} keeps this package alone reading {expected[0]} and "
            f"exmergo-dex-core alone {expected[1]}, so the reader moved"
        )
        assert difference == expected, (
            f"this package alone reads {difference[0]}, exmergo-dex-core alone "
            f"{difference[1]}; {why}, and the case goes to the owner (#250, ruling 3.1)"
        )
