#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""List the candidates for this repository's registries, for a person to sort.

Run it from the repository root:

    python scripts/registry_census.py

It reads the checkout it sits in, wherever it is run from; a path given as
its one argument reads that checkout instead.

`AGENTS.md`, *Registries*, names this command: the author of a change that
adds, moves or copies a registry runs it and quotes what it prints in the pull
request (#249, ruling 8.2). It started from the census posted on #249
(comment 7529730485), whose four reads it keeps unchanged as A to D, and adds
E, the shape ruling 1.3 found that census could not see.

  A. every assignment of a literal (a scalar, or a tuple, list, set, dict or a
     call of `frozenset`, `set`, `tuple` or `dict`) at module level or in a
     class body, in `src`, `tests`, `scripts` and `examples`, leaving out the
     vendored files; each with how many other tracked files name it;
  B. every Markdown table outside a fence, by the heading above it;
  C. every tracked file that is neither Python nor Markdown;
  D. every version-shaped literal (a pin operator before a version, or a
     Python 3.1x minor) that appears in more than one tracked file;
  E. every environment variable name set in a tracked file and written in
     more than one: set as a YAML key, as a shell assignment, or in Python as
     an `environ` or `env` item or through `setenv`.

Each read is a superset. Which lines are registries is a person's reading, by
what `AGENTS.md` says a registry is; this script holds no list of where any
registry lives, which ruling 8.2 did not take.

It reads the files `git ls-files` lists, as they are in the working tree, and
writes nothing: no file, and no git index refresh (`--no-optional-locks`).
What it does not see is printed at the end of every run, so a quote of its
output carries its own limits.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

#: Where section A looks, as path prefixes from the root.
SCANNED = ("src/", "tests/", "scripts/", "examples/")

#: Tracked files read as bytes are skipped by suffix rather than decoded.
BINARY = (".png", ".jpg", ".ico")

#: A call of one of these on literals counts as a literal collection.
COLLECTION_CALLS = frozenset({"frozenset", "set", "tuple", "dict"})

#: The vendored files are the ones `AGENTS.md`'s class B command names, and
#: their self-tests. Read from there, so this script keeps no copy of the list.
CLASS_B = re.compile(r'--class-b "([^"]+)"', re.S)
SELF_TEST = re.compile(r"scripts/test_check_[^/]+\.py")

#: A pin operator before a dotted version, or a Python 3.1x minor.
VERSION = re.compile(
    r"(?:[A-Za-z0-9_.\[\]-]+\s*(?:==|~=|>=|<=|<)\s*\d+(?:\.\d+)+)|(?:\b3\.1\d\b)"
)

#: Section E. An environment variable name is upper case, starting with a letter.
_NAME = r"[A-Z][A-Z0-9_]*"
YAML_SET = re.compile(rf"^[ \t]+({_NAME}):", re.M)
SHELL_SET = re.compile(rf"(?<![\w$.{{-])({_NAME})=(?!=)")
PYTHON_SET = re.compile(
    rf"""(?:\benviron|\benv)\[\s*["']({_NAME})["']\s*\]\s*=(?!=)"""
    rf"""|\bsetenv\(\s*["']({_NAME})["']"""
)

NOT_SEEN = (
    "a count written as a word, and a fact in prose outside a table",
    "a literal assigned inside a function (A)",
    "anything in a vendored file (A)",
    "a version written without a pin operator, other than a Python 3.1x minor (D)",
    "a name passed by a channel other than an environment variable, such as a"
    " step output, a command-line flag or a config key (E)",
    "an environment variable set under a computed name, or in Python as a"
    " dict key or through `update` or `setdefault` (E)",
    "an environment variable name with a lower-case letter (E)",
    "whether a file that writes a name reads it: a comment counts (E)",
    "a file git does not track",
)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _vendored(root: Path, tracked: list[str]) -> set[str]:
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    block = CLASS_B.search(agents)
    if block is None:
        sys.exit(
            "registry census: no --class-b list in AGENTS.md, so the vendored"
            " files cannot be told apart"
        )
    vendored = set(block.group(1).replace("\\\n", " ").split())
    return vendored | {p for p in tracked if SELF_TEST.fullmatch(p)}


def _literalish(node: ast.expr) -> bool:
    if isinstance(node, (ast.Constant, ast.Tuple, ast.List, ast.Set, ast.Dict)):
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in COLLECTION_CALLS
    )


def _assigned(body: list[ast.stmt]) -> Iterator[tuple[ast.Assign | ast.AnnAssign, str]]:
    for node in body:
        if isinstance(node, ast.Assign) and _literalish(node.value):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    yield node, target.id
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
            and _literalish(node.value)
        ):
            yield node, node.target.id


def _kind(value: ast.expr) -> str:
    if isinstance(value, ast.Constant):
        return f"scalar {type(value.value).__name__}"
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        return value.func.id
    return type(value).__name__


def section_a(texts: dict[str, str], vendored: set[str]) -> None:
    print("\n== A. literal assignments ==")
    count = 0
    for path, text in texts.items():
        if not path.endswith(".py") or path in vendored or not path.startswith(SCANNED):
            continue
        tree = ast.parse(text)
        sites = [(node, name) for node, name in _assigned(tree.body)]
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            sites += [(node, f"{cls.name}.{name}") for node, name in _assigned(cls.body)]
        for node, name in sites:
            word = re.compile(rf"\b{re.escape(name.split('.')[-1])}\b")
            others = sum(1 for q, t in texts.items() if q != path and word.search(t))
            print(
                f"{path}:{node.lineno}: {name} [{_kind(node.value)}]"
                f" named in {others} other file(s)"
            )
            count += 1
    print(f"A: {count} assignment(s)")


def section_b(texts: dict[str, str]) -> None:
    print("\n== B. Markdown tables ==")
    count = 0
    for path, text in texts.items():
        if not path.endswith(".md"):
            continue
        heading, in_table, fence = "(top)", False, False
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith(("```", "~~~")):
                fence = not fence
            if fence:
                continue
            if line.startswith("#"):
                heading = line.strip()
            starts = line.startswith("|")
            if starts and not in_table:
                print(f"{path}:{lineno}: under {heading[:80]!r}: {line[:60]}")
                count += 1
            in_table = starts
    print(f"B: {count} table(s)")


def section_c(tracked: list[str]) -> None:
    print("\n== C. tracked files neither Python nor Markdown ==")
    others = [p for p in tracked if not p.endswith((".py", ".md"))]
    for path in others:
        print(path)
    print(f"C: {len(others)} file(s)")


def section_d(texts: dict[str, str]) -> None:
    print("\n== D. version-shaped literals in more than one file ==")
    where: dict[str, set[str]] = defaultdict(set)
    for path, text in texts.items():
        for match in VERSION.finditer(text):
            where[re.sub(r"\s+", "", match.group(0))].add(path)
    multi = {k: v for k, v in where.items() if len(v) > 1}
    for literal in sorted(multi, key=lambda k: (-len(multi[k]), k)):
        files = multi[literal]
        print(f"{literal}: {len(files)} files: {', '.join(sorted(files))}")
    print(f"D: {len(multi)} literal(s) in more than one file")


def _set_names(path: str, text: str) -> set[str]:
    if path.endswith(".py"):
        return {a or b for a, b in PYTHON_SET.findall(text)}
    names = set(SHELL_SET.findall(text))
    if path.endswith((".yml", ".yaml")):
        names |= set(YAML_SET.findall(text))
    return names


def section_e(texts: dict[str, str]) -> None:
    print("\n== E. environment variable names set in a file and written in more than one ==")
    setters: dict[str, set[str]] = defaultdict(set)
    for path, text in texts.items():
        for name in _set_names(path, text):
            setters[name].add(path)
    count = 0
    for name in sorted(setters):
        word = re.compile(rf"\b{re.escape(name)}\b")
        named = {p for p, t in texts.items() if word.search(t)} - setters[name]
        if len(setters[name]) + len(named) < 2:
            continue
        print(f"{name}")
        print(f"  set in: {', '.join(sorted(setters[name]))}")
        print(f"  written, not set, in: {', '.join(sorted(named)) or '(none)'}")
        count += 1
    print(f"E: {count} name(s)")


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    tracked = _git(root, "ls-files").splitlines()
    head = _git(root, "rev-parse", "--short=7", "HEAD").strip()
    changed = _git(root, "status", "--porcelain", "--untracked-files=no").splitlines()
    vendored = _vendored(root, tracked)
    texts = {
        p: (root / p).read_text(encoding="utf-8", errors="replace")
        for p in tracked
        if (root / p).is_file() and not p.endswith(BINARY)
    }
    print(f"registry census, read at {head}")
    print(f"tracked files that differ from {head} in the working tree: {len(changed)}")
    print(f"vendored, left out of A: {len(vendored)} files")
    section_a(texts, vendored)
    section_b(texts)
    section_c(tracked)
    section_d(texts)
    section_e(texts)
    print("\n== not seen ==")
    for item in NOT_SEEN:
        print(f"- {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
