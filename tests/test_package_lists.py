# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The package's own lists, each compared with the source it lists (#262).

#249's ruling 5.2 compares each hand-declared list whose source is in the tree
with that source, by a test in the step that runs without the engine. Three of
them are here:

- **Each module's `__all__`, both ways, with the public names it defines.** A
  public name a module defines is a name bound at the module's top level, by a
  `def`, a `class` or an assignment, including one under a top-level `if` or
  `try`; not bound by an import; and not starting with an underscore. Every
  such name is listed, and every listed name is one, with two exceptions: a
  dunder the module defines, which is `__version__` in the package's
  `__init__`; and, in `__init__` alone, a name imported from a module of the
  package, which that module's own `__all__` must list. A module with no
  `__all__` exports every public name by definition, so it has nothing to
  compare. A module that binds `__all__` in a form this cannot read, more
  than once or as anything but a literal list, is refused rather than read as
  having none. The load-time check at the foot of each module holds only that a
  listed name is defined.
- **`checks._METADATA_KEYS`, both ways, with the constants in `checks.py`
  whose values begin `dagster_dex/`.** Its load-time check holds the keys
  distinct, and nothing more.
- **`dex._KNOWN_OPTIONS` with what `project_from_context` reads,** one case
  per listed option, the way #250's ruling 5.1 holds the kept list of dbt keys
  to the parser. Each case passes the option and asserts what it changes, so
  it is red when the factory stops reading that option. The cases are drawn
  from the set itself, so an option added to it with no case here is red too.
  The other direction fails closed: the factory refuses an option the set does
  not list before it reads any.

Engine-free and orchestrator-free: `project_from_context` imports neither to
build a project, so this file runs in the control.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

import pytest

from dagster_dex import checks
from dagster_dex.artifact import dumps
from dagster_dex.conformance import (
    a_semantic_definition,
    a_single_key_declaration,
    a_source_declaration,
)
from dagster_dex.dex import _KNOWN_OPTIONS, ProjectContext, project_from_context
from dagster_dex.model import ProjectDeclarations, ProjectModel

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "dagster_dex"
MODULES = sorted(path.stem for path in PACKAGE.glob("*.py"))
if not MODULES:
    raise RuntimeError(f"no module found under {PACKAGE}, so there is no __all__ to compare")


# --- `__all__` ---------------------------------------------------------------


def _top_level(tree: ast.Module) -> list[ast.stmt]:
    """The module's top-level statements, those under an `if` or `try` included."""

    pending: list[ast.stmt] = list(tree.body)
    found: list[ast.stmt] = []
    while pending:
        node = pending.pop()
        found.append(node)
        if isinstance(node, ast.If):
            pending.extend([*node.body, *node.orelse])
        elif isinstance(node, ast.Try):
            pending.extend([*node.body, *node.orelse, *node.finalbody])
            for handler in node.handlers:
                pending.extend(handler.body)
    return found


def _bound(node: ast.stmt) -> set[str]:
    """The names one top-level statement binds other than by importing."""

    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    targets: list[ast.expr] = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    return {
        name.id
        for target in targets
        for name in ast.walk(target)
        if isinstance(name, ast.Name)
    }


def _read(module: str) -> tuple[set[str], dict[str, str | None], list[str] | None]:
    """What `module` defines, what it imports and from which module of the
    package (``None`` for one outside it), and its `__all__` (``None`` when it
    has none)."""

    tree = ast.parse((PACKAGE / f"{module}.py").read_text(encoding="utf-8"))
    defined: set[str] = set()
    imported: dict[str, str | None] = {}
    bindings: list[ast.stmt] = []
    for node in _top_level(tree):
        if isinstance(node, ast.ImportFrom):
            sibling = node.module if node.level == 1 else None
            imported.update({alias.asname or alias.name: sibling for alias in node.names})
        elif isinstance(node, ast.Import):
            imported.update({(alias.asname or alias.name).split(".")[0]: None for alias in node.names})
        names = _bound(node)
        if "__all__" in names:
            bindings.append(node)
        defined |= names - {"__all__"}
    return defined, imported, _listed(module, bindings)


def _listed(module: str, bindings: list[ast.stmt]) -> list[str] | None:
    """The names `__all__` lists, read from its one binding, or ``None`` for
    a module that binds none.

    Any other form is refused rather than read as no `__all__`: a module
    whose list this cannot read would otherwise leave the comparison while
    looking compared.
    """

    if not bindings:
        return None
    (node, *rest) = bindings
    value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
    if rest or value is None:
        pytest.fail(
            f"dagster_dex.{module} binds __all__ other than once, by a plain or "
            f"annotated assignment of a literal list, so its names cannot be read here"
        )
    try:
        return [str(name) for name in ast.literal_eval(value)]
    except ValueError:
        pytest.fail(f"dagster_dex.{module}'s __all__ is not a literal list, so it cannot be read here")


def _sibling_all(module: str) -> set[str]:
    return set(_read(module)[2] or ())


@pytest.mark.parametrize("module", MODULES)
def test_all_lists_every_public_name_the_module_defines_and_nothing_else(module):
    defined, imported, listed = _read(module)
    public = {name for name in defined - imported.keys() if not name.startswith("_")}
    if listed is None:
        return  # no `__all__`: a star import takes every public name by definition

    unlisted = sorted(public - set(listed))
    assert not unlisted, (
        f"dagster_dex.{module} defines public name(s) its __all__ does not list: "
        f"{unlisted}. List each, or make it private; removing a listed name is a "
        f"breaking change"
    )

    dunders = {name for name in defined if name.startswith("__") and name.endswith("__")}
    reexported = {
        name
        for name, sibling in imported.items()
        if module == "__init__" and sibling is not None and name in _sibling_all(sibling)
    }
    stray = sorted(set(listed) - public - dunders - reexported)
    assert not stray, (
        f"dagster_dex.{module}'s __all__ lists name(s) that are not public names "
        f"it defines: {stray}"
    )


# --- `_METADATA_KEYS` -----------------------------------------------------------


def test_metadata_keys_are_the_constants_whose_values_begin_dagster_dex():
    constants = {
        name: value
        for name, value in vars(checks).items()
        if isinstance(value, str) and value.startswith("dagster_dex/")
    }
    # The floor: an empty walk would agree with an empty tuple.
    assert constants, "checks.py holds no constant beginning dagster_dex/"

    missing = sorted(name for name, value in constants.items() if value not in checks._METADATA_KEYS)
    assert not missing, f"constants not in checks._METADATA_KEYS: {missing}"
    stray = sorted(set(checks._METADATA_KEYS) - set(constants.values()))
    assert not stray, f"checks._METADATA_KEYS holds value(s) no dagster_dex/ constant has: {stray}"


# --- `_KNOWN_OPTIONS` -----------------------------------------------------------


class _Key:
    def __init__(self, name: str) -> None:
        self.path = (name,)


class _Definition:
    """The three public attributes `from_asset_graph` reads. No orchestrator."""

    def __init__(self, name: str) -> None:
        self.keys = [_Key(name)]
        self.asset_deps: dict = {}
        self.metadata_by_key: dict = {}


#: Module-level, so the factory reaches it by dotted path through `importlib`
#: as it would reach a real code location.
ASSETS = [_Definition("dim_date")]
TARGET = f"{__name__}:ASSETS"


def _read_options(**options) -> ProjectDeclarations:
    return project_from_context(ProjectContext(options=options))._project.declarations()


def _directory(tmp_path: Path, name: str, text: str) -> str:
    directory = tmp_path / name
    directory.mkdir()
    (directory / "dim_date.yml").write_text(text, encoding="utf-8", newline="\n")
    return str(directory)


def _artifact(tmp_path: Path) -> None:
    path = tmp_path / "demo_project.json"
    path.write_text(
        dumps(
            name="from_the_artifact",
            models=[ProjectModel(name="fact_orders", layer="gold")],
            generated_at="2026-12-09T00:00:00Z",
        ),
        encoding="utf-8",
    )
    declarations = _read_options(artifact=str(path))
    assert (declarations.name, [m.name for m in declarations.models]) == (
        "from_the_artifact",
        ["fact_orders"],
    )


def _assets(tmp_path: Path) -> None:
    assert [m.name for m in _read_options(assets=TARGET).models] == ["dim_date"]


def _name(tmp_path: Path) -> None:
    assert _read_options(assets=TARGET, name="demo_project").name == "demo_project"


def _declarations(tmp_path: Path) -> None:
    directory = _directory(tmp_path, "declarations", a_single_key_declaration())
    keys = _read_options(assets=TARGET, declarations=directory).declared_keys
    assert [(k.model, k.columns) for k in keys] == [("dim_date", ("date",))]


def _semantics(tmp_path: Path) -> None:
    directory = _directory(tmp_path, "semantics", a_semantic_definition())
    models = _read_options(assets=TARGET, semantics=directory).semantic_models
    assert [m.name for m in models] == ["mart_revenue"]


def _sources(tmp_path: Path) -> None:
    directory = _directory(tmp_path, "sources", a_source_declaration())
    sources = _read_options(assets=TARGET, sources=directory).sources
    assert [(s.table, s.read_by) for s in sources] == [("orders_export_v1", ("dim_date",))]


def _relations(tmp_path: Path) -> None:
    models = _read_options(assets=TARGET, relations={"dim_date": "analytics.dim_date"}).models
    assert [m.relation for m in models] == ["analytics.dim_date"]


#: How each listed option is shown read. Keyed by the option, and the cases
#: below are drawn from `_KNOWN_OPTIONS`, not from these keys.
READS: dict[str, Callable[[Path], None]] = {
    "artifact": _artifact,
    "assets": _assets,
    "declarations": _declarations,
    "name": _name,
    "relations": _relations,
    "semantics": _semantics,
    "sources": _sources,
}


@pytest.mark.parametrize("option", sorted(_KNOWN_OPTIONS))
def test_the_factory_reads_each_listed_option(option, tmp_path):
    assert option in READS, (
        f"'{option}' is a known option with no case showing project_from_context "
        f"reads it. Add one to READS."
    )
    READS[option](tmp_path)
