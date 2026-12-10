# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""A design document names code, and nothing else checks that the code is there.

`docs/design/` describes how the package works and links every decision to
where it is made. Both halves rot quietly: a module is renamed and the
document still names the old one, a heading is reworded and the link to it
still renders, it just lands at the top of the page. Neither is an error
anywhere, so this file makes them one.

What it checks, per document (the directory's `README.md` describes the
convention and is not itself a document):

  - the header: Status, Describes and Reviewed, in that order, first after
    the title, with a Status of `living`, `frozen` or `dead`;
  - every backticked path on the Describes line exists in the tree;
  - every backticked `dagster_dex.<module>.<name>` resolves, by import and
    attribute lookup, rather than by a text search a stale name could pass;
  - every relative inline link reaches a file, spelled with its case, and its
    anchor a heading there, in the documents, in the README beside them and in
    the repository's own `README.md`; and so does every absolute link into
    this repository's `blob/main/` or `tree/main/`, read as a path in the
    tree (#249, ruling 3.5). A link form this file does not read is refused
    rather than skipped.

And, per table, that the tables listing a set the code holds list exactly
that set (#249, rulings 5.5, 6.1, 7.4 and 7.9; #299):

  - the two tier tables, in the repository's `README.md` and `AGENTS.md`,
    name the protocols `tier_of` tests, read from its source; and the
    upstream column of `AGENTS.md`'s names methods its protocols in
    `exmergo_dex_core.adapters.project` have, where the engine is installed;
  - the write tier's table names the frozen dataclasses in
    `dagster_dex.protocol.__all__`, the contracts table the `*Contract`
    classes in `dagster_dex.conformance.__all__`, each of whose *Tier* cells
    begins with a tier `tier_of` returns, and *Step 2* the functions in
    `dagster_dex.declarations.__all__`;
  - the jobs table names every job of the workflows its *Workflow* column
    names, by the name GitHub shows, apart from the jobs `_JOBS_LEFT_OUT`
    gives a reason for; the axes table's *Job* column names job ids that
    exist;
  - the guard table's *Kind* cells hold only `_KINDS`, which its lead-in
    defines exactly; and `docs/design/README.md` states `_STATUSES`, and
    writes `_LABELS` in its example header and in the bullets under it.

**What it cannot check is whether the prose is true.** A document whose named
paths and symbols all exist can still describe them wrongly; the Reviewed line
is the record of someone having read the two side by side.

Engine-free and orchestrator-free, so it runs in the control step: resolving
`dagster_dex.dex` imports nothing from the engine, because that module defers
every engine import to the call that needs it.
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import inspect
import os
import re
import textwrap
from pathlib import Path

import pytest
import yaml

from dagster_dex import conformance, declarations, protocol

REPO = Path(__file__).resolve().parent.parent
DESIGN = REPO / "docs" / "design"
WORKFLOWS = REPO / ".github" / "workflows"
VERIFICATION = DESIGN / "verification.md"

_STATUSES = frozenset({"living", "frozen", "dead"})
#: The kinds of red arm a *Kind* cell of *Where each guard's red arm lives*
#: may hold: `standing`, `recorded`, both as `standing and recorded`, in this
#: order, or `none` alone. The table's lead-in defines exactly these words
#: (#249, rulings 6.1 and 7.9); where an arm was recorded is said in the *Red
#: arm* cell.
_KINDS = ("standing", "recorded", "none")
#: The jobs *The jobs, and what each one proves* leaves out on purpose, by
#: workflow and job id, each with its reason (#249, ruling 5.5). A job of a
#: workflow the table names is in the table or here, never both and never
#: neither.
_JOBS_LEFT_OUT = {
    ("checks.yml", "markdown"): "lints the Markdown's form; it holds no claim about the package",
    ("checks.yml", "closing-keywords"): "a vendored guard on the pull request's text, not on the package",
    ("checks.yml", "pr-title"): "a vendored guard on the pull request's title, not on the package",
    ("checks.yml", "pull-request-target"): "a vendored guard on the workflows' triggers, not on the package",
    ("checks.yml", "third-party-pins"): "a vendored guard on the workflows' action pins, not on the package",
    ("checks.yml", "power-of-ten"): (
        "the vendored coding-standard checker; the standard's claim is stated in AGENTS.md, "
        "*Change workflow*, and its red arm is the guard table's vendored row"
    ),
    ("publish.yml", "publish"): (
        "uploads a tagged release; it acts rather than checks, and the release path is left "
        "out of the guard table on this page too"
    ),
    ("publish.yml", "release"): "creates the GitHub Release for a tag after `publish`; it acts rather than checks",
    ("publish.yml", "rehearse"): "the upload rehearsed against TestPyPI on a dispatch; it acts rather than checks",
}
_LABELS = ["Status", "Describes", "Reviewed"]
_BULLET = re.compile(r"^- \*\*(\w+):\*\*\s*(.*)$")
_TICKED = re.compile(r"`([^`]+)`")
#: The call form, `dagster_dex.dex.load()`, is read too: this package's own
#: prose writes methods that way, and a name followed by parentheses that fell
#: out of scope would be a stale name nothing checks.
_SYMBOL = re.compile(r"`(dagster_dex(?:\.[A-Za-z_]\w*)+)(?:\([^`]*\))?`")
#: An inline link, with an optional `<...>` around its target and an optional
#: title after it. Every `](` in a document has to be read by this pattern, so
#: a form it does not know is a failure rather than an unread link.
_LINK = re.compile(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
#: Forms this file does not read, refused so they cannot go unchecked.
_UNREAD = (
    (
        "a link into the tree not written as an inline link",
        re.compile(
            r"(?<!\]\()(?<!\]\(<)https?://(?:www\.)?github\.com/catincloud-labs/dagster-dex/"
            r"(?:blob|tree)/",
            re.I,
        ),
    ),
    ("a reference-style link definition", re.compile(r"^ {0,3}\[[^\]]+\]:\s", re.M)),
    ("an HTML link", re.compile(r"<a\s[^>]*href", re.I)),
)
#: Where an absolute link into this repository's tree starts. The README is the
#: package's page on PyPI, so its links into the tree are written this way.
_TREE_URL = "https://github.com/catincloud-labs/dagster-dex/"
_INTO_TREE = re.compile(re.escape(_TREE_URL) + r"(?:blob|tree)/main/([^?#]+)(?:\?[^#]*)?$")
_CODE_SPAN = re.compile(r"`[^`\n]*`")
_FENCE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.M | re.S)
_HEADING = re.compile(r"^#{1,6} (.+?)\s*$", re.M)


def _documents() -> list[Path]:
    return sorted(p for p in DESIGN.glob("*.md") if p.name != "README.md")


def _ids() -> list[str]:
    return [p.name for p in _documents()]


def _markdown() -> list[Path]:
    """The documents, the README beside them and the repository's README,
    whose links are read too."""

    return [*sorted(DESIGN.glob("*.md")), REPO / "README.md"]


def _exists_exactly(path: Path) -> bool:
    """Does ``path`` exist inside the repository, spelled with this case?

    ``Path.exists`` answers yes for `agents.md` on a case-insensitive
    filesystem, and the link would then break on the Linux runner and on
    GitHub. Walking each directory listing holds the spelling on every
    platform, so a run at a Windows desk answers what CI answers.
    """

    # `normpath`, not `resolve`: on Windows `resolve` returns the spelling on
    # disk, which is the answer this function exists not to accept.
    try:
        parts = Path(os.path.normpath(path)).relative_to(REPO).parts
    except ValueError:
        return False
    here = REPO
    for part in parts:
        if not here.is_dir() or part not in os.listdir(here):
            return False
        here = here / part
    return True


def _header(text: str) -> list[tuple[str, str]]:
    """The bullets between the title and the first blank line, continuations
    joined. Anything else in that position is returned too, so a header that
    does not come first reads as a wrong label rather than as no header."""

    lines = text.splitlines()
    assert lines and lines[0].startswith("# "), "the first line must be the title"
    body = lines[1:]
    while body and not body[0].strip():
        body = body[1:]
    bullets: list[tuple[str, str]] = []
    for line in body:
        if not line.strip():
            break
        match = _BULLET.match(line)
        if match:
            bullets.append((match.group(1), match.group(2)))
        elif line.startswith("  ") and bullets:
            label, value = bullets[-1]
            bullets[-1] = (label, f"{value} {line.strip()}")
        else:
            bullets.append(("<not a header bullet>", line))
    return bullets


def _slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation other than `-` and
    `_` dropped, spaces to hyphens."""

    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    """Every heading anchor in a markdown file, fenced code excluded, so a
    `# comment` in a shell block is not mistaken for a heading. A repeated
    heading gets GitHub's `-1`, `-2` suffixes."""

    text = _FENCE.sub("", path.read_text(encoding="utf-8"))
    seen: dict[str, int] = {}
    anchors: set[str] = set()
    for heading in _HEADING.findall(text):
        slug = _slug(heading)
        count = seen.get(slug, 0)
        anchors.add(slug if count == 0 else f"{slug}-{count}")
        seen[slug] = count + 1
    return anchors


def _resolves(dotted: str) -> bool:
    """Import the longest module prefix of ``dotted``, then walk the rest as
    attributes. A module that is missing because the prefix is too long is the
    expected miss; any other missing module is a real failure and raises."""

    parts = dotted.split(".")
    for cut in range(len(parts), 0, -1):
        name = ".".join(parts[:cut])
        try:
            found: object = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name and (name == exc.name or name.startswith(exc.name + ".")):
                continue
            raise
        for attribute in parts[cut:]:
            # A dataclass field with no default is not a class attribute, so
            # `hasattr` misses `ProjectModel.name` while it finds
            # `ProjectModel.relation`. The field table answers for both.
            fields = getattr(found, "__dataclass_fields__", {})
            if attribute in fields:
                found = fields[attribute]
            elif hasattr(found, attribute):
                found = getattr(found, attribute)
            else:
                return False
        return True
    return False


def test_there_are_design_documents_to_check():
    """The floor. Every test below is parametrized over the documents, and an
    empty parameter set is a skip, not a failure."""

    assert "dagster-to-dex.md" in _ids()
    assert REPO / "README.md" in _markdown(), "the repository's README is not read for links"


@pytest.mark.parametrize("path", _documents(), ids=_ids())
def test_the_header_comes_first_and_names_a_known_status(path):
    bullets = _header(path.read_text(encoding="utf-8"))
    assert [label for label, _ in bullets] == _LABELS, (
        f"{path.name}: the header must be exactly the bullets {_LABELS}, first "
        f"after the title; found {bullets}"
    )
    values = dict(bullets)
    status = values["Status"].split()[0] if values["Status"].split() else ""
    assert status in _STATUSES, (
        f"{path.name}: Status {status!r} is not one of {sorted(_STATUSES)}"
    )
    assert re.search(r"\d{4}-\d{2}-\d{2}", values["Reviewed"]) and re.search(
        r"`[0-9a-f]{7,40}`", values["Reviewed"]
    ), f"{path.name}: Reviewed must give a date and a backticked commit sha"


@pytest.mark.parametrize("path", _documents(), ids=_ids())
def test_every_described_path_exists(path):
    values = dict(_header(path.read_text(encoding="utf-8")))
    named = _TICKED.findall(values.get("Describes", ""))
    assert named, f"{path.name}: the Describes line names no backticked path"
    missing = [token for token in named if not _exists_exactly(REPO / token)]
    assert not missing, f"{path.name}: Describes names paths not in the tree: {missing}"


@pytest.mark.parametrize("path", _documents(), ids=_ids())
def test_every_named_symbol_resolves(path):
    symbols = sorted(set(_SYMBOL.findall(path.read_text(encoding="utf-8"))))
    missing = [symbol for symbol in symbols if not _resolves(symbol)]
    assert not missing, f"{path.name}: names that do not resolve: {missing}"


def _broken_links(path: Path, text: str) -> list[str]:
    """Every link in ``text``, read as written in ``path``, that lands nowhere.

    A relative link is read from ``path``'s directory. An absolute link into
    this repository's ``blob/main/`` or ``tree/main/`` is read from the root
    of the tree (#249, ruling 3.5): the README is the package's page on PyPI,
    so its links into the tree are absolute. A query string after the path is
    not part of it. Any other link with a scheme is not read: one to another
    site, one to a page of this repository that is not a file, and one into
    the tree spelled any other way (`http://`, another case of the
    organisation, `blob/HEAD/`, a commit, `raw/`), which ruling 3.5 does not
    name. A link into the tree written as an autolink or a bare address is
    refused by `_UNREAD`, rather than skipped.
    """

    text = _FENCE.sub("", text)
    links = _LINK.findall(text)
    # A code span renders no link, so an address written in one is not a link.
    spans_out = _CODE_SPAN.sub("", text)
    broken = [label for label, pattern in _UNREAD if pattern.search(spans_out)]
    if text.count("](") != len(links):
        broken.append("an inline link in a form this file cannot read")
    for link in links:
        target, _, anchor = link.partition("#")
        into_tree = _INTO_TREE.match(target)
        if into_tree:
            resolved = REPO / into_tree.group(1)
        elif re.match(r"[a-z]+:", link):
            continue
        else:
            resolved = path.parent / target if target else path
        if not _exists_exactly(resolved):
            broken.append(f"{link} (no such file)")
        elif anchor and resolved.suffix == ".md" and anchor not in _anchors(resolved):
            broken.append(f"{link} (no such heading)")
    return broken


@pytest.mark.parametrize("path", _markdown(), ids=[p.relative_to(REPO).as_posix() for p in _markdown()])
def test_every_link_into_the_tree_reaches_its_target(path):
    broken = _broken_links(path, path.read_text(encoding="utf-8"))
    assert not broken, f"{path.name}: links that land nowhere: {broken}"


@pytest.mark.parametrize(
    "link, cause",
    [
        (f"{_TREE_URL}blob/main/NO_SUCH.md", "no such file"),
        (f"{_TREE_URL}tree/main/no_such_directory", "no such file"),
        (f"{_TREE_URL}blob/main/AGENTS.md#no-such-heading", "no such heading"),
        (f"{_TREE_URL}blob/main/NO_SUCH.md?plain=1", "no such file"),
    ],
    ids=["blob file", "tree directory", "heading", "query string"],
)
def test_an_absolute_link_into_the_tree_that_lands_nowhere_is_refused(link: str, cause: str):
    """The absolute branch's firing arms, planted in a copy of the README."""

    readme = REPO / "README.md"
    planted = readme.read_text(encoding="utf-8") + f"\n[planted]({link})\n"
    assert _broken_links(readme, planted) == [f"{link} ({cause})"]


def test_the_symbol_check_reads_a_known_name_both_ways():
    """Calibration on the resolver itself, both arms, so a green run of the
    test above is not a resolver that accepts everything or nothing."""

    assert _resolves("dagster_dex.dex.EditableDexProject.edit_path")
    assert _resolves("dagster_dex.model.ProjectModel.name")
    assert not _resolves("dagster_dex.dex.EditableDexProject.no_such_method")
    assert not _resolves("dagster_dex.model.ProjectModel.no_such_field")
    assert not _resolves("dagster_dex.no_such_module.anything")
    assert _SYMBOL.findall("`dagster_dex.dex.EditableDexProject.load()`") == [
        "dagster_dex.dex.EditableDexProject.load"
    ]


def test_the_link_reader_refuses_what_it_cannot_read():
    """The link pattern's scope, both arms: a titled link is read, a
    reference-style definition is refused, and a case-mismatched path is not
    found even where the filesystem would say it was."""

    assert _LINK.findall('[a](NOPE.md "t")') == ["NOPE.md"]
    assert _UNREAD[1][1].search("[ref]: ../../NO_SUCH.md")
    assert _UNREAD[0][1].search(f"see <{_TREE_URL}blob/main/AGENTS.md>")
    assert _UNREAD[0][1].search(f"see {_TREE_URL}tree/main/docs")
    assert not _UNREAD[0][1].search(f"[a]({_TREE_URL}blob/main/AGENTS.md)")
    assert not _UNREAD[0][1].search(f"[a](<{_TREE_URL}blob/main/AGENTS.md>)")
    assert _exists_exactly(REPO / "AGENTS.md")
    assert not _exists_exactly(REPO / "agents.md")


def test_the_slug_matches_github_on_a_heading_with_code_and_quotes():
    """The one heading shape here most likely to slug wrongly."""

    heading = 'The names in `protocol.py` are OURS, and must not be "fixed" to match'
    assert _slug(heading) == "the-names-in-protocolpy-are-ours-and-must-not-be-fixed-to-match"


def _section(path: Path, heading: str) -> list[str]:
    """The lines under ``heading`` in ``path``, up to the next heading of any
    level, fenced code removed. A heading that is not there fails, so a
    renamed section cannot leave its table unread."""

    lines = _FENCE.sub("", path.read_text(encoding="utf-8")).splitlines()
    starts = [i for i, line in enumerate(lines) if re.fullmatch(r"#{1,6} " + re.escape(heading) + r"\s*", line)]
    assert len(starts) == 1, f"{path.name}: expected one heading {heading!r}, found {len(starts)}"
    section: list[str] = []
    for line in lines[starts[0] + 1 :]:
        if _HEADING.match(line):
            break
        section.append(line)
    return section


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _table(path: Path, heading: str, first: str) -> list[dict[str, str]]:
    """The rows of the table under ``heading`` whose header's first cell is
    ``first``, each keyed by the header. A table with no rows fails: every
    comparison below would pass vacuously on one."""

    section = _section(path, heading)
    header = [i for i, line in enumerate(section) if line.startswith("|") and _cells(line)[0] == first]
    assert len(header) == 1, f"{path.name}, {heading!r}: expected one table headed {first!r}"
    names = _cells(section[header[0]])
    rows: list[dict[str, str]] = []
    for line in section[header[0] + 2 :]:
        if not line.startswith("|"):
            break
        rows.append(dict(zip(names, _cells(line))))
    assert rows, f"{path.name}, {heading!r}: the table has no rows"
    return rows


def _tier_of_protocols() -> dict[str, int]:
    """Each protocol `tier_of` tests, with the tier its branch returns, read
    from the function's source: `if isinstance(project, X): return N`."""

    tree = ast.parse(textwrap.dedent(inspect.getsource(protocol.tier_of)))
    tested: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Call):
            if isinstance(node.test.func, ast.Name) and node.test.func.id == "isinstance":
                returned = node.body[0]
                assert isinstance(returned, ast.Return) and isinstance(returned.value, ast.Constant)
                tested[ast.unparse(node.test.args[1])] = returned.value.value
    assert tested, "no `isinstance` branch read out of `tier_of`; the reader no longer matches its shape"
    return tested


def _both_ways(listed: list[str], held: set[str]) -> list[str]:
    repeated = sorted({name for name in listed if listed.count(name) > 1})
    return (
        [f"no row for {name}" for name in sorted(held - set(listed))]
        + [f"a row naming {name}, which is not in the code" for name in sorted(set(listed) - held)]
        + [f"more than one row naming {name}" for name in repeated]
    )


def _first_ticked(cell: str, prefix: str = "") -> str:
    """The name in the first code span of ``cell``, its ``prefix`` and any
    method after it removed: `ProjectSource.declarations()` is
    `ProjectSource`."""

    ticked = _TICKED.findall(cell)
    assert ticked, f"a cell names nothing in backticks: {cell!r}"
    name = ticked[0]
    assert name.startswith(prefix), f"{name!r} does not start with {prefix!r}"
    return name[len(prefix) :].split(".")[0].split("(")[0]


@pytest.mark.parametrize(
    "name, heading, column",
    [
        ("README.md", "The seam, in three tiers", "Tier"),
        ("AGENTS.md", 'The names in `protocol.py` are OURS, and must not be "fixed" to match', "here"),
    ],
    ids=["README.md", "AGENTS.md"],
)
def test_a_tier_table_names_the_protocols_tier_of_tests(name: str, heading: str, column: str):
    listed = [_first_ticked(row[column]) for row in _table(REPO / name, heading, column)]
    wrong = _both_ways(listed, set(_tier_of_protocols()))
    assert not wrong, f"{name}, {heading!r}: {wrong}"


_OURS = 'The names in `protocol.py` are OURS, and must not be "fixed" to match'
#: A method an upstream cell names: `Protocol.method()`, or `.method()`
#: continuing the cell's last protocol, as in `MaintainProject.transform_layer()`
#: + `.semantic_layer()`.
_UPSTREAM_METHOD = re.compile(r"(\w+)?\.(\w+)\(\)")


def _upstream_methods() -> list[tuple[str, str]]:
    """Each (protocol, method) the upstream column of `AGENTS.md`'s table names."""

    named: list[tuple[str, str]] = []
    for row in _table(REPO / "AGENTS.md", _OURS, "here"):
        (cell,) = [value for header, value in row.items() if header.startswith("upstream")]
        protocol_name = ""
        for span in _TICKED.findall(cell):
            found = _UPSTREAM_METHOD.fullmatch(span)
            assert found, f"an upstream cell names {span!r}, which is not `Protocol.method()` or `.method()`"
            protocol_name = found.group(1) or protocol_name
            assert protocol_name, f"{span!r} continues no protocol"
            named.append((protocol_name, found.group(2)))
    assert named, "the upstream column names no method"
    return named


def test_the_upstream_column_names_methods_upstreams_protocols_have():
    """The column is another tool's vocabulary, compared with that tool where it
    is installed (#249, decision 5; #299): each method a cell names exists on
    the protocol it names, in `exmergo_dex_core.adapters.project`. One way, since
    a method upstream adds makes no row wrong. It skips where the engine is
    absent and runs in every step that installs it and runs `tests`."""

    upstream = pytest.importorskip("exmergo_dex_core.adapters.project")
    wrong = [
        f"{protocol_name}.{method}()"
        for protocol_name, method in _upstream_methods()
        if not hasattr(getattr(upstream, protocol_name, None), method)
    ]
    assert not wrong, f"AGENTS.md names upstream methods the installed engine does not define: {wrong}"


def test_the_write_tiers_table_names_the_frozen_dataclasses():
    held = set()
    for name in protocol.__all__:
        found = getattr(protocol, name)
        if isinstance(found, type) and dataclasses.is_dataclass(found) and found.__dataclass_params__.frozen:
            held.add(name)
    rows = _table(DESIGN / "implementing-a-format.md", "The seam, in tiers", "Type")
    listed = [_first_ticked(row["Type"], "dagster_dex.protocol.") for row in rows]
    wrong = _both_ways(listed, held)
    assert not wrong, f"implementing-a-format.md, the write tier's vocabulary: {wrong}"


def _contract_rows() -> list[dict[str, str]]:
    return _table(DESIGN / "implementing-a-format.md", "The contracts and their hooks", "Contract")


def test_the_contracts_table_names_the_contracts_conformance_exports():
    held = {
        name
        for name in conformance.__all__
        if name.endswith("Contract") and isinstance(getattr(conformance, name), type)
    }
    listed = [_first_ticked(row["Contract"], "dagster_dex.conformance.") for row in _contract_rows()]
    wrong = _both_ways(listed, held)
    assert not wrong, f"implementing-a-format.md, *The contracts and their hooks*: {wrong}"


def test_every_tier_cell_begins_with_a_tier_tier_of_returns():
    tiers = set(_tier_of_protocols().values())
    wrong = [
        row["Tier"]
        for row in _contract_rows()
        if not (re.match(r"\d+\b", row["Tier"]) and int(row["Tier"].split(",")[0].split()[0]) in tiers)
    ]
    assert not wrong, f"*Tier* cells that do not begin with one of {sorted(tiers)}: {wrong}"


def test_step_2_names_the_parsers_declarations_exports():
    held = {name for name in declarations.__all__ if inspect.isfunction(getattr(declarations, name))}
    rows = _table(DESIGN / "dagster-to-dex.md", "Step 2: the declarations, and the neutral model", "Constructor argument")
    listed = [_first_ticked(row["Parser"], "dagster_dex.declarations.") for row in rows]
    wrong = _both_ways(listed, held)
    assert not wrong, f"dagster-to-dex.md, *Step 2*: {wrong}"


def _jobs(workflow: str) -> dict[str, str]:
    """Each job of ``workflow`` by id, with the name GitHub shows for it: its
    `name:`, matrix expressions included, or its id where it has none."""

    data = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))
    return {job_id: str(job.get("name", job_id)) for job_id, job in data["jobs"].items()}


def _shown_as(name: str) -> re.Pattern[str]:
    """A job's name as a pattern a table cell is matched against in full: a
    matrix expression stands for one word, so `python 3.x (engine-free)`
    reads `python ${{ matrix.python }} (engine-free)`."""

    return re.compile(r"\S+".join(re.escape(part) for part in re.split(r"\$\{\{.*?\}\}", name)))


def test_the_jobs_table_names_every_job_of_its_workflows():
    rows = _table(VERIFICATION, "The jobs, and what each one proves", "Job")
    wrong: list[str] = []
    named: set[tuple[str, str]] = set()
    workflows: set[str] = set()
    for row in rows:
        workflow = _first_ticked(row["Workflow"]) + ".yml"
        workflows.add(workflow)
        jobs = _jobs(workflow)
        if not _TICKED.findall(row["Job"]):
            wrong.append(f"the row {row['Job']!r} names no job in backticks")
        for shown in _TICKED.findall(row["Job"]):
            hits = [job_id for job_id, name in jobs.items() if _shown_as(name).fullmatch(shown)]
            if len(hits) == 1 and (workflow, hits[0]) in named:
                wrong.append(f"more than one row naming {shown!r}")
            if len(hits) == 1:
                named.add((workflow, hits[0]))
            else:
                wrong.append(f"the row {shown!r} matches {len(hits)} jobs of {workflow}, not one")
    every = {(workflow, job_id) for workflow in workflows for job_id in _jobs(workflow)}
    wrong += [f"{job} is neither in the table nor left out" for job in sorted(every - named - _JOBS_LEFT_OUT.keys())]
    wrong += [f"{job} is both in the table and left out" for job in sorted(named & _JOBS_LEFT_OUT.keys())]
    wrong += [f"{job} is left out but is no job of a named workflow" for job in sorted(_JOBS_LEFT_OUT.keys() - every)]
    assert not wrong, f"verification.md, *The jobs, and what each one proves*: {wrong}"


def test_the_axes_table_names_jobs_that_exist():
    ids = {job_id for path in WORKFLOWS.glob("*.yml") for job_id in _jobs(path.name)}
    rows = _table(VERIFICATION, "The axes CI runs", "Axis")
    named = [name for row in rows for name in _TICKED.findall(row["Job"]) if not name.endswith(".yml")]
    assert named, "the axes table's *Job* column names no job"
    wrong = [name for name in named if name not in ids]
    assert not wrong, f"verification.md, *The axes CI runs*: *Job* cells naming no job id: {wrong}"


def _guard_section() -> list[str]:
    return _section(VERIFICATION, "Where each guard's red arm lives")


def _is_a_kind(cell: str) -> bool:
    """`none` alone, or one or both of the other kinds, in `_KINDS`'s order."""

    words = cell.split(" and ")
    if words == ["none"]:
        return True
    return words == [kind for kind in _KINDS if kind != "none" and kind in words]


def test_every_kind_cell_holds_only_the_defined_kinds():
    rows = _table(VERIFICATION, "Where each guard's red arm lives", "Guard")
    wrong = [f"{row['Guard']}: {row['Kind']!r}" for row in rows if not _is_a_kind(row["Kind"])]
    assert not wrong, f"*Kind* cells holding other than {sorted(_KINDS)}: {wrong}"


def test_the_guard_tables_lead_in_defines_exactly_the_kinds():
    section = _guard_section()
    table = next(i for i, line in enumerate(section) if line.startswith("|"))
    lead_in = " ".join(section[:table])
    defined = {word.lower() for word in re.findall(r"\b(\w+) means\b", lead_in)}
    assert defined == set(_KINDS), f"the lead-in defines {sorted(defined)}; the *Kind* cells take {sorted(_KINDS)}"


def test_the_design_readme_states_the_statuses_the_header_check_takes():
    text = (DESIGN / "README.md").read_text(encoding="utf-8")
    statement = re.findall(r"^- \*\*Status\*\* is (.*?), as the first word", text, re.M)
    assert len(statement) == 1, "docs/design/README.md: expected one statement of the Status vocabulary"
    stated = set(_TICKED.findall(statement[0]))
    assert stated == _STATUSES, f"docs/design/README.md states {sorted(stated)}; the check takes {sorted(_STATUSES)}"


def test_the_design_readme_writes_the_labels_the_header_check_takes():
    """The example header and the bullets under it in `docs/design/README.md`
    each write the labels `_LABELS` holds, in its order (#299), held as the
    statuses are by the test above (#249, ruling 7.4)."""

    text = (DESIGN / "README.md").read_text(encoding="utf-8")
    section = text.partition("\n## The header\n")[2].partition("\n## ")[0]
    fence = _FENCE.search(section)
    assert fence, "docs/design/README.md: *The header* holds no example"
    example = re.findall(r"^- \*\*(\w+):\*\*", fence.group(0), re.M)
    bullets = re.findall(r"^- \*\*(\w+)\*\* ", _FENCE.sub("", section), re.M)
    assert example == _LABELS, f"the example writes {example}; the check takes {_LABELS}"
    assert bullets == _LABELS, f"the bullets write {bullets}; the check takes {_LABELS}"
