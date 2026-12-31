# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Our format against **dex-core's own** project contract, not ours.

This file is the acceptance criterion from `exmergo/dex#144`, run rather than
asserted: *a format implemented in a separate package, depending only on the
published wheel, passes the conformance suite without importing anything private.*
Every import below is public, and this distribution is not theirs.

`tests/test_conformance.py` runs OUR contract against the same format. The two are
not redundant. Ours checks that the neutral model says what we meant; theirs checks
that dex-core can safely read us. A format can satisfy either one alone.

Skipped wholesale when dex-core is absent, exactly as `test_dex_bridge.py` is, so
the engine-free claim stays testable. The CI step that proves that claim `--ignore`s
this file rather than relying on the skip, because a skip is not a signal.

**But a skip is exactly what would hide this file failing to do its job.** So the
skip is for developers only: set ``DEX_UPSTREAM_CONTRACT_REQUIRED=1`` and the import
becomes hard, turning "the contract went missing or got renamed" from a green skip
into a collection error. CI sets it. Without that, a dex-core that stopped providing
`adapters.conformance` would leave this whole file quietly unrun and the job green.

That hazard did NOT retire with the branch install. It used to read "a fork branch
that stopped providing it", because until 2026-08-07 this ran against a ref on our own
fork; `adapters.conformance` now ships in **v1.5.2** and the pin is ordinary. A yank,
a revert or a bad bump reaches the same unrun-and-green state a rewritten branch did,
so the variable is load-bearing against a release too.

Needs a dex-core carrying `adapters.conformance` - v1.5.2 or later; see the package
README for the command.
"""

from __future__ import annotations

import inspect
import os
import pathlib
import re
import tempfile

import pytest

# The variable's name is the criterion guard's, read from where the guard
# defines it rather than written again here (#249, ruling 7.6), so the hard
# import below and the guard's zero-skip rule always arm on one name.
from conftest import REQUIRED_ENV

from dagster_dex import DagsterProject, ProjectModel
from dagster_dex.conformance import (
    a_composite_key_declaration,
    a_join_declaration,
    a_single_key_declaration,
    malformed_yaml,
)

if os.environ.get(REQUIRED_ENV) == "1":
    import exmergo_dex_core.adapters.conformance as conformance
else:
    pytest.importorskip("exmergo_dex_core", reason="the [dex] extra is not installed")
    conformance = pytest.importorskip(
        "exmergo_dex_core.adapters.conformance",
        reason=(
            "this dex-core predates the project conformance contract "
            f"(exmergo/dex#192, released in v1.5.2); set {REQUIRED_ENV}=1 "
            "to make this a failure instead"
        ),
    )

from exmergo_dex_core.adapters.project import (  # noqa: E402
    ExploreProject,
    MaintainProject,
    ProjectContext,
    tier_of,
)
from exmergo_dex_core.adapters.project_resolver import (  # noqa: E402
    build_project,
    resolve_project_factory,
)
from exmergo_dex_core.errors import ConfigurationError  # noqa: E402

from dagster_dex.dex import DexProject, project_from_context  # noqa: E402

#: Every assertion in this file is upstream's to make, which is what the marker
#: says. `conftest.py` holds marked tests to ZERO skips whenever
#: `DEX_UPSTREAM_CONTRACT_REQUIRED=1`, because a skipped conformance assertion is
#: a criterion not met rather than one met quietly - upstream declines to judge a
#: format on assertions it cannot reach, and the skip reason says so out loud.
#:
#: Module scope on purpose: it propagates to every test inherited from an
#: upstream contract class, which is most of what runs here and none of what is
#: written here.
pytestmark = pytest.mark.criterion

MODELS = (
    ProjectModel(name="dim_date", layer="silver"),
    ProjectModel(name="fact_sessions", depends_on=("dim_date",), layer="gold"),
)

#: The semantic fixture for `SemanticProjectContract`, written here rather than taken
#: from `dagster_dex.conformance`, because upstream's hook wants ONE model
#: carrying both resolved and unresolved fields and our two builders deliberately keep
#: them apart: `a_semantic_definition` maps everything, `a_semantic_definition_without_
#: expr` maps nothing, and both name the same model, so concatenating them would
#: declare it twice.
#:
#: **Mixing them is the point rather than a convenience.** Upstream's hook asks for
#: at least one field mapping to `None` *if the format can produce one*, and ours can.
#: An all-resolved fixture would make
#: `test_a_categorical_dimension_maps_only_to_a_real_column` pass trivially: with no
#: unresolved categorical anywhere in the layer, it cannot separate a format that
#: correctly leaves one out of `categorical_dimensions` from one that invents a column
#: to keep it in. That is the equal-fixture-sides failure, in the one suite whose judge
#: is upstream rather than us.
#:
#: All three routes to `None` are here: `region` omits `expr` **and** is
#: `type: categorical`, which is the only unresolved state that can reach a *required*
#: value on the far side; `revenue_with_fee` declares an expression rather than a bare
#: column name.
_SEMANTIC_MODEL = "mart_revenue"
_SEMANTIC_DECLARATION = (
    "semantic_models:\n"
    f"  - name: {_SEMANTIC_MODEL}\n"
    f"    model: ref('{_SEMANTIC_MODEL}')\n"
    "    dimensions:\n"
    "      - name: date\n"
    "        type: time\n"
    "        expr: date\n"
    "      - name: provider\n"
    "        type: categorical\n"
    "        expr: provider\n"
    "      - name: region\n"
    "        type: categorical\n"
    "    measures:\n"
    "      - name: daily_revenue_net\n"
    "        agg: sum\n"
    "        expr: daily_revenue_net\n"
    "      - name: revenue_with_fee\n"
    "        agg: sum\n"
    "        expr: daily_revenue_net * 1.2\n"
)


def _wrapped(**sources) -> DexProject:
    """Our format, wearing their seam."""

    return DexProject(
        DagsterProject(
            MODELS,
            name="demo_project",
            declaration_sources=sources.get("declarations", {}),
            semantic_sources=sources.get("semantics", {}),
        )
    )


#: The warehouse table placement is asked about. It is also a model name here,
#: which is a property of this fixture rather than of the format: `edit_path`
#: takes the table as the warehouse spells it, and placement does not translate
#: a table through a model's relation into the model's name.
_PLACEABLE_TABLE = "dim_date"


def _editable_wrapped(*, declaring: bool = False) -> DexProject:
    """The same format with a declarations directory on a real disk.

    A fresh directory per call. Both of upstream's write assertions call the
    staging hook and one of them writes, so a shared directory would let the
    second see what the first left behind - and a staged conflict that is not
    freshly staged is not staging anything.

    **Empty by default, and that is upstream's requirement rather than a
    convenience.** `make_project()` feeds the tier-1 assertions, several of which
    check that a project declaring nothing says so without raising, so a fixture
    that declared a key would fail them for a reason having nothing to do with
    the write tier. The directory still exists, which is what the tier turns on:
    editability is having somewhere for an edit to land, not having something
    there already.
    """

    import tempfile
    from pathlib import Path

    from dagster_dex.dex import EditableDexProject
    from dagster_dex.project import EditableDagsterProject

    root = Path(tempfile.mkdtemp())
    directory = root / "declarations"
    directory.mkdir()

    declarations: dict[str, str] = {}
    if declaring:
        target = directory / f"{_PLACEABLE_TABLE}.yml"
        target.write_text(
            a_single_key_declaration(_PLACEABLE_TABLE, "date"),
            encoding="utf-8",
            newline="\n",
        )
        declarations[f"declarations/{_PLACEABLE_TABLE}.yml"] = target.read_text(
            encoding="utf-8"
        )

    return EditableDexProject(
        EditableDagsterProject(
            MODELS,
            root=root,
            surface=("declarations",),
            name="demo_project",
            declaration_sources=declarations,
        ),
        declarations_prefix="declarations",
    )


def _artifact_backed(*, declaring: bool = False) -> DexProject:
    """The same format over the transport production actually configures.

    An `artifact:` for the graph and a `declarations:` directory beside it. Built
    through `project_from_context` rather than by constructing the classes,
    because WHICH class the artifact route returns is the thing this shape is
    about: reaching for `EditableDexProject` here would assert that the class
    works and say nothing about whether that route ever returns one.

    Empty by default for the same reason `_editable_wrapped` is - the tier-1
    assertions need a project that declares nothing and says so. The artifact
    carries no declarations either, so there is nothing to supersede and no
    disclosure note, which keeps that note out of the tier-2 assertions.
    """

    import tempfile as _tempfile
    from pathlib import Path

    from dagster_dex.artifact import dumps
    from dagster_dex.dex import ProjectContext, project_from_context

    root = Path(_tempfile.mkdtemp())
    directory = root / "declarations"
    directory.mkdir()
    if declaring:
        (directory / f"{_PLACEABLE_TABLE}.yml").write_text(
            a_single_key_declaration(_PLACEABLE_TABLE, "date"),
            encoding="utf-8",
            newline="\n",
        )

    (root / "project.json").write_text(
        dumps(
            name="demo_project",
            models=MODELS,
            generated_at="2026-01-01T00:00:00Z",
        ),
        encoding="utf-8",
    )

    # Relative, which is the form a real `.dex/config.yml` carries and the form
    # that exercises resolution against `repo_root`.
    return project_from_context(
        ProjectContext(
            repo_root=str(root),
            options={"artifact": "project.json", "declarations": "declarations"},
        )
    )


def _an_edit_against_a_changed_target(project):
    """Upstream's conflict hook, over whatever project it is handed.

    Shared by both write-tier classes rather than copied into each: the two
    differ only in how the project was built, which is the entire point of
    running the contracts twice, and a second copy of the hook would be free to
    drift into exercising something else.
    """

    from pathlib import Path

    from exmergo_dex_core.dbt_project import Edit

    view = project.load()
    root = Path(view.root)
    key = f"declarations/{_PLACEABLE_TABLE}.yml"
    target = root / key

    edits = [
        Edit(
            path=key,
            new_content="models: []\n",
            old_content_hash=view.files[key].sha256,
        )
    ]

    # The human, arriving mid-review. Everything above is the proposal, and this
    # line is the state the write tier exists to notice.
    target.write_text(
        "models: [{name: edited_by_a_human}]\n", encoding="utf-8", newline="\n"
    )

    return project, root, edits, lambda: target.read_text(encoding="utf-8")


def _a_clean_edit(project):
    """Upstream's optional oracle (1.7.0, their #336): a clean edit and its reader.

    Without this hook `test_a_refused_apply_leaves_every_target_alone` can only ask
    what `write_edits` *reported*, so a writer that lands half a mixed edit set and
    says it wrote nothing still passes. With it the clean target is read directly
    and the all-or-nothing claim is checked against the project rather than the
    report -- the over-reporting writer this repository's own six-leg driver caught
    at leg 6, now asserted by the shipped contract instead of by a local harness.

    A CREATE inside the declared surface, pinned truthfully to absence
    (`old_content_hash=None`): the staged project holds only the conflict target,
    so a clean edit against an existing file would be the conflict itself. The
    reader returns the file's content or `None`, and a refused apply must leave it
    `None`.
    """

    from pathlib import Path

    from exmergo_dex_core.dbt_project import Edit

    view = project.load()
    target = Path(view.root) / "declarations" / "dex_conformance_clean_probe.yml"
    edit = Edit(
        path="declarations/dex_conformance_clean_probe.yml",
        new_content="models: []\n",
        old_content_hash=None,
    )
    return edit, lambda: target.read_text(encoding="utf-8") if target.exists() else None


class TestDagsterProjectAgainstDexCore(
    conformance.DeclaringProjectContract,
    conformance.SemanticProjectContract,
    conformance.MaintainProjectContract,
):
    """Tier 2, plus the content mix-in. Inherits every tier-1 assertion.

    **This was `ExploreProjectContract` until the `expr` fix.** The narrower class was not a
    statement about their contract, it was our parser discarding the `expr:` that
    gives each measure its physical column. Widening it here is the assertion that
    the plumbing landed: if `semantic_layer()` regressed, this class stops
    satisfying the tier and the whole file fails rather than one test.
    """

    def make_project(self) -> DexProject:
        return _wrapped()

    def make_unreadable_project(self) -> DexProject:
        # Our format's real unparseable state: a declaration source that is not
        # YAML. Overridden rather than left to skip, because the never-raises
        # assertions are the ones worth the most and we can actually reach the
        # state they describe.
        return _wrapped(declarations={"broken.yml": malformed_yaml()})

    def a_project_declaring_a_unique_key(self) -> tuple[DexProject, str, str]:
        project = _wrapped(
            declarations={"keys.yml": a_single_key_declaration("dim_date", "date")}
        )
        return project, "dim_date", "date"

    def a_project_declaring_a_join(self) -> tuple[DexProject, str, str, str, str]:
        project = _wrapped(
            declarations={
                "joins.yml": a_join_declaration(
                    "fact_sessions", "date", "dim_date", "date"
                )
            }
        )
        return project, "fact_sessions", "date", "dim_date", "date"

    # -- the content hooks upstream added after the suite could not see them ----

    def a_project_declaring_a_composite_key(self):
        """Four columns, from our own builder rather than hand-rolled YAML.

        The model is `fact_orders`, which this test's two-model graph does not
        build, and that is deliberate rather than sloppy. The reference tree this
        format was developed against carries NO composite grains at
        all: dbt's `unique` test is column level, so declaring one member of a
        composite alone would be false rather than partial, and its generator says
        so. The composite case therefore lives only in our conformance builder, and
        this is the first thing that reads it through upstream's contract.

        A declaration naming a model the graph does not build is a supported state
        for us, kept with a note rather than dropped, so it costs a note here and
        nothing else.
        """

        project = _wrapped(
            declarations={"composite.yml": a_composite_key_declaration()}
        )
        return (
            project,
            "fact_orders",
            ("date", "provider", "product_id", "order_type"),
        )

    def a_project_declaring_a_join_with_differently_named_sides(self):
        """The mirroring case, which our own suite already had and theirs did not.

        `product_url -> canonical_url`, the same pair our `test_a_join_keeps_the_two_sides_
        apart_when_they_are_named_differently` uses, because that is the mutation it
        was written for: `to_columns=(field,)` mutated to `to_columns=(column,)`
        left our whole suite green until a differently-named case existed.
        """

        project = _wrapped(
            declarations={
                "asymmetric.yml": a_join_declaration(
                    from_model="fact_pageviews",
                    from_column="product_url",
                    to_model="dim_product",
                    to_column="canonical_url",
                )
            }
        )
        return project, "fact_pageviews", "product_url", "dim_product", "canonical_url"

    def a_project_declaring_a_semantic_model(self):
        """The O12 assertion, now owed to upstream's contract rather than only ours.

        The resolved fields carry `expr:`, which is what a COMPLETE declaration looks
        like in our vocabulary and is the half we used to throw away - the half that
        decides whether `dangling_reference` can run at all.

        The unresolved ones are the honest answer rather than a gap, and upstream's
        hook asks for at least one: an expression is not a column name, and neither is
        an absent `expr`. Handing a consumer that resolves column names an invented one
        manufactures a reference that cannot resolve. Both are disclosed through
        `semantic_layer_notes()`.

        **This fixture is mixed on purpose; see `_SEMANTIC_DECLARATION`.** An
        all-resolved one would let
        `test_a_categorical_dimension_maps_only_to_a_real_column` pass without ever
        exercising what it checks, because `region` - categorical *and* unresolved -
        is the only shape that can tell a correct exclusion from an invented column.
        """

        project = _wrapped(semantics={"semantic.yml": _SEMANTIC_DECLARATION})
        return (
            project,
            _SEMANTIC_MODEL,
            {"date": "date", "provider": "provider", "region": None},
            {"daily_revenue_net": "daily_revenue_net", "revenue_with_fee": None},
        )


class _FactoryKey:
    def __init__(self, name: str) -> None:
        self.path = (name,)


class _FactoryDefinition:
    """The three public attributes `from_asset_graph` reads. No orchestrator.

    Mirrors the fake in `test_dex_bridge.py` rather than importing it: one test
    module reaching into another couples their collection order, and the surface
    being faked is three attributes.
    """

    def __init__(self, keys, deps=None, metadata=None) -> None:
        self.keys = keys
        self.asset_deps = deps or {}
        self.metadata_by_key = metadata or {}


_DIM_DATE = _FactoryKey("dim_date")
_FACT = _FactoryKey("fact_sessions")

#: Module level so the factory reaches it by dotted path exactly as it would reach
#: a real code location, which makes `empty_context()` a genuine round trip through
#: `importlib` rather than a stub handed in.
#:
#: Deliberately the same two models as `MODELS` above, because upstream's contract
#: asks that `empty_context()` return the context reaching the project
#: `make_project()` returns. The two classes below then describe one project built
#: two ways, and a divergence between them is a real finding rather than an
#: artifact of two different fixtures.
UPSTREAM_FACTORY_ASSETS = [
    _FactoryDefinition([_DIM_DATE], metadata={_DIM_DATE: {"layer": "silver"}}),
    _FactoryDefinition(
        [_FACT],
        deps={_FACT: [_DIM_DATE]},
        metadata={_FACT: {"layer": "gold"}},
    ),
]

#: A declarations directory holding YAML that will not parse, for
#: `make_unreadable_project()` below. Built at import and held for the process:
#: `project_from_context` reads declarations off the filesystem, and the hook it
#: feeds takes no pytest fixtures.
_BROKEN_DECLARATIONS = tempfile.TemporaryDirectory()
(pathlib.Path(_BROKEN_DECLARATIONS.name) / "broken.yml").write_text(
    malformed_yaml(), encoding="utf-8"
)


def _factory_context(**options) -> ProjectContext:
    """A context naming the fake graph, the way a configuration entry would."""

    base = {"assets": f"{__name__}:UPSTREAM_FACTORY_ASSETS"}
    base.update(options)
    return ProjectContext(options=base)


def test_the_entry_point_resolves_through_dex_cores_own_scan():
    """The third check on the entry point, and the only one from THEIR side.

    Two already exist and neither proves this. `test_packaging.py` asserts the
    metadata string starts with `dagster_dex.dex:`, deliberately without loading
    it, because it runs in the engine-free step. `test_dex_bridge.py` asserts the
    exact string and hand-loads it through `importlib.metadata`.

    Both read the registration. Neither runs dex-core's resolution, and dex-core's
    resolution is the thing that was broken from `0.1.0` until 1.6.0 began
    exercising it - the group was declared, nothing looked it up, and there was no
    moment at which it could have failed. Asserting a string is not asserting that
    a scan finds it.

    Identity rather than `callable()`: anything with `__call__` satisfies the
    weaker check, including the class this entry point used to name by mistake.
    """

    assert resolve_project_factory("dagster") is project_from_context


def test_the_resolved_format_builds_a_tier_2_project():
    """Tier 2 specifically, because tier 1 fails silently rather than loudly.

    `construct_project` enforces only the `ExploreProject` floor. A format that
    resolved, built, and satisfied tier 1 while losing tier 2 would serve every
    `maintain` command an empty blast radius without erroring anywhere - which is
    the shape this package's own `Freshness` tri-state exists to avoid elsewhere.
    """

    project = build_project("dagster", _factory_context(name="demo_project"))

    assert isinstance(project, ExploreProject)
    assert isinstance(project, MaintainProject)
    assert tier_of(project) == 2

    # `name` on the seam is the FORMAT identifier, not the instance name. The
    # `name` option above sets the graph's name and deliberately does not surface
    # here, which is exactly why a test asserting `project.name == "demo_project"`
    # would look right and be wrong.
    assert project.name == "dagster"


def test_our_refusals_reach_a_host_as_a_configuration_error():
    """What a HOST catches, which is not what the factory raises.

    `test_dex_bridge.py` asserts `project_from_context` raises `ValueError` naming
    the bad option. That is true and it is under-specified in two ways this test
    pins, because `ConfigurationError` subclasses `ValueError` and so the existing
    assertion passes either side of the boundary without discriminating.

    `construct_project` re-raises a `ConfigurationError` untouched and wraps
    anything else. This package's refusals are plain `ValueError`s raised through
    a lazily-imported boundary, so they always take the wrap branch: the type a
    host sees is always `ConfigurationError`, never the `ValueError` we raised.

    The middle assertion is the load-bearing one. Upstream's wrap embeds `{exc}`,
    and refusing an option BY NAME is the whole reason `_KNOWN_OPTIONS` exists. If
    upstream ever stops embedding the cause, a typo produces a generic "failed to
    build" naming nothing, and this package's most useful refusal degrades to
    noise without anything going red.
    """

    with pytest.raises(ConfigurationError) as refusal:
        build_project("dagster", _factory_context(declerations="/tmp/x"))

    # Not merely "a ValueError": the exact type, since one is a subclass of the
    # other and the weaker assertion cannot tell the wrap from its absence.
    assert type(refusal.value) is ConfigurationError

    # Our sentence survived the wrap and still names the option.
    assert "declerations" in str(refusal.value)

    # And we did NOT start raising ConfigurationError ourselves, which would take
    # the pass-through branch and change what a host reads.
    assert isinstance(refusal.value.__cause__, ValueError)
    assert not isinstance(refusal.value.__cause__, ConfigurationError)


class TestDagsterProjectBuiltFromContext(
    conformance.ProjectFactoryContract,
    conformance.MaintainProjectContract,
):
    """The same tier-2 contract, against a project **dex built** rather than one
    handed over.

    Separate from the class above rather than folded into it, and both are worth
    running. That one proves the format is correct when a host constructs it; this
    one proves it is reachable the way dex reaches it, which is the only door open
    to a host running dex as a subprocess. A format can pass the first and fail
    the second, and this package has done exactly that: the behavioural suite was
    green for months while the registered entry point could not build anything at
    all.

    **This docstring made that claim before it was true, and the correction is
    the point rather than an embarrassment.** `build()` called
    `project_from_context` directly - the local symbol, bypassing the entry-point
    scan and `construct_project` entirely - while the sentence above promised the
    resolved path. So the file asserted the exact property it did not check, in a
    package whose own recorded lesson is that *a declared-but-unresolved extension
    point is not evidence that registration works*. It now goes through
    `build_project`, which is what the sentence always said.

    Routing through the resolver buys two assertions for free, and neither was
    reachable before:

    - `construct_project` applies `isinstance(project, ExploreProject)` and names
      what is missing. That is the check making `DexProject`'s wrapper
      load-bearing rather than merely documented - return the bare
      `DagsterProject` and it fails with *"missing name, definitions"*.
    - Upstream's own refusal assertions now see the error type a **host** sees,
      which is not the one the factory raises. See
      `test_our_refusals_reach_a_host_as_a_configuration_error`.

    **The cost, stated rather than discovered:** every failure in this class now
    has two possible causes - the format, or the resolution in front of it. The
    three tests immediately above exist so a resolver break is attributed by its
    own name before this class is read.

    `ProjectFactoryContract` goes first so its `make_project()` supplies every
    inherited assertion below with a factory-built project. That is the whole point
    of mixing it in front: without it these would run against a hand-built instance
    again and the construction path would stay unexercised.

    **What this does not prove.** The assets are fakes, so a green run here says
    the factory, the dotted-path resolution and the reduction agree; it says nothing
    about real `dagster` objects. An end-to-end `maintain snapshot` against a live
    asset graph is what covers that, and it does not run in CI.
    """

    tier = MaintainProject

    def build(self, context) -> ExploreProject:
        # `build_project`, not `project_from_context`. The name string goes
        # through dex-core's own resolution - shipped formats, then a dotted
        # path, then the `exmergo_dex_core.projects` entry-point scan - and the
        # result through `construct_project`'s tier floor. That is the path a
        # host takes, and calling the local symbol here is what made this
        # class's docstring false.
        return build_project("dagster", context)

    def empty_context(self):
        # No `repo_root`: this format is keyed by an importable module, and the
        # context is built the way a real configuration entry would produce it.
        return ProjectContext(
            options={"assets": f"{__name__}:UPSTREAM_FACTORY_ASSETS", "name": "demo_project"}
        )

    def make_unreadable_project(self) -> DexProject:
        # Overridden rather than left to skip, for the reason the class above
        # overrides it: the never-raises assertions are the ones worth the most,
        # and this format can actually reach the state they describe. An absolute
        # path so no `repo_root` is needed to resolve it.
        return self.build(
            ProjectContext(
                options={
                    "assets": f"{__name__}:UPSTREAM_FACTORY_ASSETS",
                    "declarations": _BROKEN_DECLARATIONS.name,
                }
            )
        )


def test_the_tier_we_reach_is_two_and_three_is_declined():
    """The tier boundary is asserted, so moving it stays a decision.

    Both directions matter. Reaching tier 2 is what lets this format be a drift
    baseline, and losing either layer method would silently drop it back to tier 1
    where `maintain` stops asking. Declining tier 3 is a live decision rather than a
    permanent one: the models cannot receive an edit, but the declarations are
    hand-written files that can.

    **The blockers moved on 2026-08-11** and the write path landed here on
    2026-08-18, so what this asserts is no longer "tier 3 is declined" but
    **which** projects decline it. The tier is per instance and cannot be
    anything else: both protocols are `runtime_checkable`, so they match on a
    method being present, and a `write_edits` on the shared class would have
    every instance claim the tier and then refuse at call time.

    **The mixed case is the test.** A project reduced from a graph with
    declarations on disk reaches 3; one built from text alone stays at 2.
    Asserting either half on its own passes on an implementation that answers the
    same way for both, which is precisely what this split exists to rule out.

    This assertion previously read `== 1` and was named
    `..._and_that_is_deliberate`, describing the gap as a finding about a tier
    bundling two channels. That was wrong twice, and the history is kept in
    `DexProject`'s docstring; "deliberate" was doing the work of "unfinished".
    """

    from exmergo_dex_core.adapters.project import (
        EditableProject,
        MaintainProject,
        PlacingProject,
        tier_of,
    )

    read_only = _wrapped()
    writable = _editable_wrapped()

    assert tier_of(read_only) == 2
    assert isinstance(read_only, MaintainProject)
    assert not isinstance(read_only, EditableProject)
    # `PlacingProject` (dex-core 1.6.4, exmergo/dex#263) sits BESIDE the tiers
    # rather than inside them, so `tier_of()` says nothing about it in either
    # direction and neither line above implies the one after it. Upstream's write
    # gate reads the capability directly, so this is the assertion that decides
    # whether reconcile's proposals stay advisory for our format.
    assert not isinstance(read_only, PlacingProject)

    assert tier_of(writable) == 3
    assert isinstance(writable, EditableProject)
    assert isinstance(writable, PlacingProject)


def test_the_format_name_is_forwarded_not_duplicated():
    """`name` is their word for what we call `format`, and it must not drift.

    Copying the string would let the two disagree the moment either changes; a
    property cannot.
    """

    project = _wrapped()

    assert project.name == "dagster"
    assert project.name == project._project.format


#: Contracts upstream ships that this format deliberately does NOT mix in, with
#: the reason each one is declined. The value is prose because it is the whole
#: point: a decline that cannot say why is indistinguishable from an oversight.
class TestTheWriteTierAgainstDexCore(
    TestDagsterProjectAgainstDexCore,
    conformance.EditableProjectContract,
    conformance.PlacingProjectContract,
):
    """Tier 3 and placement, judged by upstream's own shipped assertions.

    **Inherits the tier-1 and tier-2 class rather than repeating its hooks**, so
    every read assertion runs against the editable project as well. That is not
    padding: the write tier is a subclass, and a subclass that quietly broke
    `definitions()` or a layer would otherwise be caught only where the read-only
    class is exercised, which is a different object.

    `PlacingProjectContract` is mixed in separately because it sits *beside* the
    tiers rather than inside them. A format implementing tier 3 without it gets
    advisory proposals and no stored plan, which is the same outcome as declining
    the tier: reconcile has nowhere to plan an edit against.
    """

    def make_project(self) -> DexProject:
        return _editable_wrapped()

    def placeable_model(self) -> str:
        return _PLACEABLE_TABLE

    def an_edit_against_a_changed_target(self):
        return _an_edit_against_a_changed_target(_editable_wrapped(declaring=True))

    def a_clean_edit(self, project):
        return _a_clean_edit(project)


class TestTheWriteTierOverTheArtifactTransport(TestTheWriteTierAgainstDexCore):
    """The same contracts again, over the transport production configures.

    **Not padding on the class above.** Until `declarations:` was admitted beside
    `artifact:`, no contract in this file judged an artifact-built project at all:
    all three shapes came from in-memory text or from `assets:`, and the
    `_DECLINED` gate below counts CONTRACTS rather than shapes, so the hole was
    invisible to it. This is the route with the one thing the others do not have -
    two keyspaces meeting, the artifact keying declarations by a bare stem and the
    directory by `<dir>/<file>` - and upstream's write assertions are exactly what
    notices a surface and a view that disagree.

    Inherits rather than repeats, so every read assertion runs here too: this
    route reaches the same classes by a different path, and a path that quietly
    built them wrong would otherwise be judged only on the write.
    """

    def make_project(self) -> DexProject:
        return _artifact_backed()

    def an_edit_against_a_changed_target(self):
        return _an_edit_against_a_changed_target(_artifact_backed(declaring=True))


#: **This was empty from 2026-08-18 until dex-core 1.9.0 shipped, and the guard
#: below caught the new arrival on the release day** - which is the half of the
#: test the entries were never the point of: a contract upstream ADDS arrives
#: silently, because one nobody mixes in runs no assertions and is invisible to a
#: suite that counts what ran. 1.6.4's `PlacingProjectContract` arrived exactly
#: that way and was noticed by hand; 1.9.0's `SemanticCatalogContract` was
#: noticed by this test going red, working as designed. 1.11.0's
#: `SemanticCatalogSourceContract` arrived the same way on 2026-09-06 and was
#: caught the same way, on the ceiling leg of `engine-ends` the next morning.
#: 1.20.4's `GraphProjectContract` was caught before its release, by the daily
#: run against dex-core's `main` (#309).
#:
#: History worth keeping, since it is the defect this repository names most
#: often. The two pre-2026-08-18 entries were stale and one had been RETRACTED
#: IN THE CODE: this mapping said tier 3 was declined "structurally" because a
#: reduction has no source of truth that can receive an edit, which is the exact
#: claim `DexProject`'s docstring withdrew on 2026-08-09. A decline that cannot
#: say why is indistinguishable from an oversight; a decline contradicting the
#: module it describes is worse, because it reads as a second opinion rather
#: than as a stale copy. => A prose field is not exempt from the rule about two
#: copies of a claim.
_DECLINED: dict[str, str] = {
    "SemanticCatalogContract": (
        "declined as UNBUILT, not as structurally impossible - the distinction "
        "the retracted tier-3 entry above failed to make. This format's "
        "semantics are real: dimensions, measures and metrics reach the tier-2 "
        "fingerprint through to_semantic_layer(). But 1.9.0's catalog channel "
        "(SemanticCatalogProject.semantic_catalog()) is a different reduction "
        "- types, labels, composition, groupable tokens - that nothing here "
        "builds yet. Until something does, `explore semantic list --local` on "
        "a dagster-dex project refuses by name through semantic_catalog_gap, "
        "which is the answer upstream designed for a declining format; an "
        "empty catalog reading as a layer with nothing in it is the failure "
        "mode the protocol itself names. Implementing the reduction is "
        "candidate work, not a foreclosed option."
    ),
}

#: Each entry below is CONDITIONAL, and the condition is a cost worth stating
#: rather than hiding. The engine range this suite runs against spans 1.10.x,
#: which ships neither contract below, and later ones, which ship one or both: an
#: unconditional entry fails the floor leg's staleness arm below for a
#: contract that legitimately is not there (mutation-checked at 1.8.0 when
#: the first was written, and at 1.10.0 for #271 and, on each entry, for #309:
#: `if True:` in place of the hasattr fails exactly there).
#: The price is that for these entries the staleness arm cannot fire - if
#: upstream removes a contract, its entry vanishes with it instead of being
#: flagged - so the arm's rot detection is suspended exactly here. Collapse
#: each to a plain entry in `_DECLINED`, which restores the arm, once the
#: `[dex]` range admits no release without its contract. In the order of the
#: conditions:
#:
#: - `SemanticCatalogSourceContract` ships from 1.11.0, the first release of
#:   its minor, so it collapses when the floor reaches that minor (`~=1.11`).
#: - `GraphProjectContract` ships from 1.20.4, a patch, so reaching its minor
#:   is not enough: `~=1.20` still admits 1.20.0 to 1.20.3, which lack it. It
#:   collapses when the floor is 1.20.4 or later, which a floor written as a
#:   minor first is at 1.21.
#:
#: `SemanticCatalogContract` above was conditional on the same terms until the
#: floor reached 1.10 (#271), past 1.9.0, the release that ships it.

#: 1.11.0 lifted the catalog assertions out of `SemanticCatalogContract` into
#: this base, so that a semantic SOURCE (native Apache Ossie documents in a
#: repository, with no project behind them) is held to the same read view as a
#: project. The base is the child's parent, so a format that mixes the child in
#: considers both through the MRO, and a format that declines the child leaves
#: the parent unconsidered - which is the exact shape this test went red on.
#: Declined for the child's reason, not a second one: this format builds no
#: read catalog yet, and it is not a semantic source either. It is a project,
#: registered under `exmergo_dex_core.projects`; the semantic-source seam is a
#: different factory this package does not supply.
if hasattr(conformance, "SemanticCatalogSourceContract"):
    _DECLINED["SemanticCatalogSourceContract"] = (
        "declined for the reason SemanticCatalogContract above is declined, of "
        "which this is the base since 1.11.0: the read-catalog assertions moved "
        "here so that a semantic source (native Ossie documents, no project) "
        "answers the same view as a project does. This format builds no "
        "catalog yet, and it is not a semantic source - it registers under "
        "exmergo_dex_core.projects, not the semantic-source seam. When the "
        "catalog reduction is built, mix SemanticCatalogContract in and both "
        "entries go together: the child's MRO considers this base."
    )

#: 1.20.4 added `GraphProject`, an optional protocol beside the tiers with one
#: method, `graph()`, and this contract to check it. Nothing this format
#: implements changed. Ruled on #309, where the options are weighed.
if hasattr(conformance, "GraphProjectContract"):
    _DECLINED["GraphProjectContract"] = (
        "declined as UNBUILT, not as impossible: an asset graph has nodes and "
        "edges to supply, and no graph() here supplies them yet. Nothing is "
        "lost by that today. At 1.20.4 no dex command asks a format for its "
        "graph(), and maintain's drift, the one graph reader a format with no "
        "files reaches, reads TransformLayer.model_refs, which this package "
        "fills. A graph built from model_refs alone is not a cheaper way in: "
        "it passes this contract while leaving out sources and undeclared "
        "tables and still answering complete, where the protocol says an edge "
        "is never dropped. Judge this again when a dex command first reads "
        "graph() from a format that is not dbt (#309)."
    )


def test_every_contract_upstream_ships_is_mixed_in_or_explicitly_declined():
    """The half a skip count cannot reach: upstream ADDING a contract.

    dex-core 1.6.4 added `PlacingProjectContract`. Nothing in this package went
    red, because a contract nobody mixes in runs no assertions - it is invisible
    to a suite that only counts what ran. Someone noticed by hand and wrote a
    paragraph explaining why the number had not moved, which is a control made
    of attention.

    Both directions are asserted, and the second is the one that rots:

    - A contract upstream ships that is neither mixed in nor declined is a gap
      in what this format is judged on, and it arrives silently at a bump.
    - A decline naming a contract upstream no longer ships is an allowance that
      outlived its reason, which is a gate with a hole in it.
    """

    shipped = {
        name
        for name in dir(conformance)
        if name.endswith("Contract") and isinstance(getattr(conformance, name), type)
    }

    mixed_in = {
        base.__name__
        for cls in (
            TestDagsterProjectAgainstDexCore,
            TestDagsterProjectBuiltFromContext,
            TestTheWriteTierAgainstDexCore,
        )
        for base in cls.__mro__
    }

    unconsidered = shipped - mixed_in - set(_DECLINED)
    assert not unconsidered, (
        "dex-core ships conformance contracts this format neither implements nor "
        f"declines: {sorted(unconsidered)}. Mix one in, or add it to _DECLINED "
        "with the reason. An unconsidered contract is an assertion nobody made."
    )

    stale = set(_DECLINED) - shipped
    assert not stale, (
        f"_DECLINED names contracts dex-core no longer ships: {sorted(stale)}. "
        "A decline that outlived its contract is an allowance with nothing "
        "behind it; delete the entry."
    )


# --- the executor's second coupling: what it reads off maintain verify (#180) --
#
# #180 named the cost: `VerifyResult`'s shape joins the project definitions as
# something an upstream release can break. These read every name the executor
# in `dagster_dex.dex` reads, at whatever engine this step installs, so a
# release that moves one goes red here rather than as a key check reading
# "not measured" for a reason nobody planted.
#
# Below the engine that judges this format the executor reads none of it, and
# that is asserted rather than skipped: a skipped criterion is a failure here.

#: The #179 reproduction's three keys, as this package declares them.
_VERIFY_DECLARATIONS = {
    "declarations/dim_date.yml": (
        "models:\n  - name: dim_date\n    columns:\n"
        "      - name: date_key\n        tests: [unique]\n"
    ),
    "declarations/dim_store.yml": (
        "models:\n  - name: dim_store\n    tests:\n"
        "      - unique_combination_of_columns:\n"
        "          combination_of_columns: [region, store_code]\n"
    ),
    "declarations/fact_orders.yml": (
        "models:\n  - name: fact_orders\n    columns:\n"
        "      - name: order_id\n        tests: [unique]\n"
    ),
}


def _verify_project() -> DagsterProject:
    return DagsterProject(
        [
            ProjectModel(name=name, relation=f"analytics.{name}")
            for name in ("dim_date", "dim_store", "fact_orders")
        ],
        name="verify_surface",
        declaration_sources=_VERIFY_DECLARATIONS,
    )


def _judges() -> bool:
    from dagster_dex.dex import VERIFY_JUDGES_FROM, engine_release

    release = tuple(int(part) for part in re.findall(r"\d+", engine_release())[:3])
    return release >= VERIFY_JUDGES_FROM


def _assert_gated():
    """Below the floor: every key unmeasured, and the engine never opened.

    What each test below asserts instead of skipping on such an engine, since
    the executor then reads none of the surface it would otherwise hold."""

    from dagster_dex.checks import claim_id
    from dagster_dex.dex import verify_declared_keys

    project = _verify_project()
    claims = [(claim_id(key), key) for key in project.declarations().declared_keys]

    def must_not_open():
        raise AssertionError("the engine was opened below the floor")

    verdicts = verify_declared_keys(claims, must_not_open)
    assert [(v.measured, v.passed) for v in verdicts] == [(False, False)] * 3


def test_the_verify_surface_the_executor_reads_is_still_there():
    if not _judges():
        _assert_gated()
        return

    import exmergo_dex_core as engine
    from exmergo_dex_core.maintain.drift import DriftFinding
    from exmergo_dex_core.maintain.results import VerifyResult

    assert "objects" in inspect.signature(engine.DexEngine.verify).parameters
    construction = inspect.signature(engine.DexEngine).parameters
    assert {"connector", "connection", "project_format", "confirmed"} <= set(construction)
    assert callable(engine.DexEngine.from_repo)
    assert callable(engine.DexEngine.project_format)
    assert {"findings", "suppressed", "warnings", "notes", "pending_confirmation", "pending_offer"} <= set(
        VerifyResult.model_fields
    )
    assert {"code", "identifier", "detail", "data"} <= set(DriftFinding.model_fields)
    # What the executor catches as "stopped before judging", and that the
    # cost gate's wanting confirmation is one of them.
    assert issubclass(engine.ConfirmationRequiredError, engine.CostGuardError)
    assert issubclass(engine.BudgetExhaustedError, engine.DexError)
    assert issubclass(engine.QueryRefusedError, engine.DexError)
    assert issubclass(engine.WarehouseQueryError, engine.DexError)
    assert issubclass(engine.ConnectorError, engine.DexError)


def test_verify_plans_every_declared_key_under_the_sources_the_executor_reads():
    """`grain_plan` over this format's definitions names each declared key,
    under the two sources the executor attributes a finding by. A source
    renamed upstream would leave every key unattributed: never failed, so a
    broken key would read as not measured."""

    if not _judges():
        _assert_gated()
        return

    from exmergo_dex_core.maintain.verify import grain_plan

    from dagster_dex.dex import to_project_definitions

    plan = grain_plan(to_project_definitions(_verify_project().declarations()))

    assert {
        model: [(sorted(c.columns), c.source) for c in candidates]
        for model, candidates in plan.items()
    } == {
        "dim_date": [(["date_key"], "unique_test")],
        "dim_store": [(["region", "store_code"], "unique_test_composite")],
        "fact_orders": [(["order_id"], "unique_test")],
    }


def _coverage(*, broken):
    """``grain_coverage`` for the three keys, as keyword arguments: every key
    proven, and every key proven but ``broken``'s. Empty below 1.17.5, whose
    result has no such field."""

    from exmergo_dex_core.maintain.results import VerifyResult

    if "grain_coverage" not in VerifyResult.model_fields:
        return {}, {}
    from exmergo_dex_core.maintain.verify import GrainCandidate, grain_record

    keys = {
        "dim_date": (["date_key"], "unique_test"),
        "dim_store": (["region", "store_code"], "unique_test_composite"),
        "fact_orders": (["order_id"], "unique_test"),
    }

    def records(broken_model):
        return [
            grain_record(
                model,
                GrainCandidate(columns=columns, source=source),
                "broken" if model == broken_model else "proven",
                rows=10,
                distinct=8 if model == broken_model else 10,
            )
            for model, (columns, source) in keys.items()
        ]

    return {"grain_coverage": records(None)}, {"grain_coverage": records(broken)}


def test_the_grain_coverage_record_the_executor_reads_is_still_there():
    """From 1.17.5: the field, and a record carrying the four keys the
    executor matches a declared key by and reads its verdict from (#194)."""

    if not _judges():
        _assert_gated()
        return

    from exmergo_dex_core.maintain.results import VerifyResult

    from dagster_dex.dex import GRAIN_COVERAGE_FROM, engine_release

    release = tuple(int(part) for part in re.findall(r"\d+", engine_release())[:3])
    carries = "grain_coverage" in VerifyResult.model_fields
    assert carries == (release >= GRAIN_COVERAGE_FROM)
    if not carries:
        return
    from exmergo_dex_core.maintain.verify import GrainCandidate, measured_grain_record

    proven = measured_grain_record("m", GrainCandidate(columns=["k"], source="unique_test"), 3, 3)
    broken = measured_grain_record("m", GrainCandidate(columns=["k"], source="unique_test"), 3, 2)
    assert {"model", "columns", "source", "status"} <= set(proven)
    assert (proven["status"], broken["status"]) == ("proven", "broken")


def test_a_real_finding_reaches_its_key_through_the_executors_reading():
    """The types themselves, built as verify builds them, read through the
    executor's attribution: one broken key fails with its count, the others
    pass. Its quiet arm is the same call with no finding."""

    if not _judges():
        _assert_gated()
        return

    from exmergo_dex_core.maintain.drift import DriftFinding
    from exmergo_dex_core.maintain.results import VerifyResult

    from dagster_dex.checks import claim_id
    from dagster_dex.dex import verify_declared_keys

    project = _verify_project()
    claims = [(claim_id(key), key) for key in project.declarations().declared_keys]
    broken = DriftFinding(
        axis="grain",
        code="grain_broken",
        identifier="dim_store",
        detail="'dim_store' declares the combination of region and store_code jointly unique",
        data={
            "model": "dim_store",
            "columns": ["region", "store_code"],
            "duplicate_count": 2,
            "source": "unique_test_composite",
        },
    )

    class Engine:
        def __init__(self, result):
            self.result = result

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def verify(self, objects=None):
            return self.result

        def project_format(self):
            return DexProject(project)

    def read(result):
        verdicts = verify_declared_keys(claims, lambda: Engine(result))
        return {
            key.model: (v.measured, v.passed, v.duplicate_count)
            for (_, key), v in zip(claims, verdicts)
        }

    # From 1.17.5 a pass needs a `proven` record (#194), so the result carries
    # one per key, built by verify's own `grain_record` as verify builds it.
    clean, violated = _coverage(broken="dim_store")
    assert read(VerifyResult(findings=[broken], **violated)) == {
        "dim_date": (True, True, None),
        "dim_store": (True, False, 2),
        "fact_orders": (True, True, None),
    }
    assert read(VerifyResult(**clean)) == {
        "dim_date": (True, True, None),
        "dim_store": (True, True, None),
        "fact_orders": (True, True, None),
    }
