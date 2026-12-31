#!/usr/bin/env python3
# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""Turn a red scheduled run into ONE issue per label here, or into nothing.

Run by `.github/workflows/upstream-main.yml` after the two contract files have
failed against upstream `main`, and by `.github/workflows/dbt-newest.yml` after
the dbt checks have failed against dbt's newest published files (#257). Never
by a green run: green is reported nowhere, and this script is not reached.

    python scripts/file_upstream_red.py --junit junit.xml \\
        --upstream-sha <sha> --run-url <url> [--last-green-sha <sha>] [--dry-run]
    python scripts/file_upstream_red.py --run dbt-newest --junit junit.xml \\
        --revisions newest.json --run-url <url> [--dry-run]

**Two labels, each de-duplicated on its own** (#250, ruling 7.5). A red whose
fix lands in `exmergo/dex` files under `LABEL`; a red against dbt's published
spelling, which is fixed here under #250's decision 3, files under
`DBT_LABEL`. Each label's open issues are read back alone, so a red of one
kind is never absorbed into an issue of the other. Every red of the dbt run
is the second kind. In the `upstream-main` run, a red that names
`FetchFailed` or `PinMismatch` from `scripts/dbt_spelling.py` is a failure to
read dbt's pinned schemas, not exmergo/dex's, and files under `DBT_LABEL` too
(#256, comment 7562348618); every other red there stays under `LABEL`.

**The dbt run's keys.** A fetch that failed is keyed on the pin and the
revision it names, `fetch::<pin>@<revision>` (`mismatch::` for a
`PinMismatch`), however many tests it stopped; the revision keeps an open red
at one revision from absorbing a red at another. A check that found
disagreements writes each on its own line opening with `FINDING`, and each
finding is a key of its own, `<test id>::<finding>`: a second disagreement
arriving while the first one's issue is open is news, and keyed on the test
id it would be absorbed. Any other red is keyed as below.

**What the issue is keyed on, and why the test id alone is not enough.** The
coverage guard in `tests/test_upstream_contract.py`, the test `_DETAIL` below
is keyed by, is ONE test id that goes red on every new upstream contract: it
fired for 1.9.0's `SemanticCatalogContract` (#64), for 1.11.0's
`SemanticCatalogSourceContract` (#86) and for `GraphProjectContract`, which
1.20.4 ships (#309). Against a moving `main` it goes red the day a contract is added and stays
red until the contract is declined by name here. De-duplicated on the test id, a
second new contract arriving while the first's issue is open would be absorbed
into it silently - the news would be the parameter, and the key would not carry
it. So that guard's key is the test id PLUS the bracketed list its assertion
message names. Parametrised tests need no such table: pytest already writes the
parameter into the id (`test_x[b]`), so the id carries the news by itself.

**Fail closed.** A red step that produced no junit file, or a junit file with no
failing testcase, is not "nothing to report" - it is the install or the
collection breaking before pytest could judge anything, and that is the case a
red-only job most needs to surface. It is filed under its own key.

**What is de-duplicated against.** Every OPEN issue carrying the red's label,
`upstream:dex` or `upstream:dbt`, read by the marker lines this script writes
into each body. The issue is also created with `area:ci`, which is never read
back, so a hand-filed red carrying its label alone still counts. A closed
issue stops counting: a red that returns after its issue was closed is news
again.

The `gh` calls live in `main` and `_file` alone; everything else is a pure function of
its inputs so `tests/test_file_upstream_red.py` can prove the keying, the
de-duplication and the fail-closed arm without a token.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

#: The repository under test. Named once; the compare and commit links below
#: are built from it.
UPSTREAM = "exmergo/dex"

#: The label every issue this script files carries, and the label it reads back
#: to find the open ones. Both directions use the same string on purpose.
LABEL = "upstream:dex"

#: The area label every issue here carries, added when the issue is created
#: and NEVER read back: de-duplication stays on `LABEL` alone (#206). Optional
#: where `LABEL` is not: a repository without it gets the issue without it,
#: and the run log says so, because a missed label must not cost a red its
#: issue.
AREA_LABEL = "area:ci"

#: The first line of every body, then a blank line. Every issue here opens
#: with a `Feeds:` line; a red against upstream feeds no milestone.
FEEDS_LINE = "Feeds: none (chore)"

#: The label a red against dbt's published spelling carries, and the label read
#: back to find those open (#250, ruling 7.5). Its description says the fix
#: lands here, under #250's decision 3. Like `LABEL`, it must exist in the
#: repository, or `gh issue create` refuses the issue and the step's log says
#: so; no step reads the two together, so a change that renames either reads
#: `gh label list --repo catincloud-labs/dagster-dex` and creates the new one.
DBT_LABEL = "upstream:dbt"

#: The runs this files for, by the workflow that names them.
RUNS = ("upstream-main", "dbt-newest")

#: What opens each line a dbt check writes for one finding.
#: `scripts/dbt_spelling.py` holds the same string as `FINDING`, and
#: `tests/test_file_upstream_red.py` holds the two equal.
FINDING = "dbt finding:"
_FINDING_LINE = re.compile(re.escape(FINDING) + r" (.+?)\s*$", re.MULTILINE)

#: A failure to read one of dbt's published files, as `scripts/dbt_spelling.py`
#: raises it: either exception's message opens with the pin's name, its
#: repository, its path and the revision read.
_FETCH = re.compile(r"\b(FetchFailed|PinMismatch): pin '([^']+)': \S+ \S+ at (\S+?)(?::| has).*$", re.MULTILINE)

#: The marker line that carries a key in an issue body. An HTML comment renders
#: as nothing, so a reader sees prose and `gh issue list --json body` sees keys.
KEY_MARKER = "upstream-main-key:"
_KEY_LINE = re.compile(r"<!--\s*" + re.escape(KEY_MARKER) + r"\s*(\S.*?)\s*-->")

#: Test names whose id is stable while the news is in the message, with the
#: pattern that extracts the news. One entry, argued in the module docstring.
#: Both arms of the coverage guard name a bracketed list, so one pattern reads
#: either arm.
_DETAIL: dict[str, re.Pattern[str]] = {
    "test_every_contract_upstream_ships_is_mixed_in_or_explicitly_declined": re.compile(
        r"(?:declines|no longer ships): (\[[^\]]*\])"
    ),
}

#: The key a red run gets when pytest left nothing to key on. Deliberately free
#: of the upstream sha, so a persistent install failure is one issue rather than
#: one per day.
NO_RESULTS_KEY = "run::failed-without-a-failing-test"

#: Issue titles take the commit form `type(scope): summary`, at most this long.
#: `scripts/check_pr_title.py` holds the same number for pull requests; the
#: test for this file judges the generated title with that checker rather than
#: trusting the two to agree.
_TITLE_MAX = 100

#: The longest issue body GitHub accepts, 65536, measured here in UTF-8 bytes
#: (#302, comment 7859076448): GitHub names the figure when it refuses a body
#: and does not say what it counts, and bytes are never fewer than characters,
#: so the measure is safe either way. A body over it is written again by
#: `_sections` without the full reports and with each headline cut to its
#: first line, at most `HEADLINE_MAX` characters, keeping every key. No step
#: reads GitHub's limit: the owner reads it against GitHub's refusal, when an
#: issue this script files is refused for its body.
BODY_MAX = 65536
HEADLINE_MAX = 300

GhRunner = Callable[[Sequence[str]], str]


@dataclass(frozen=True)
class Red:
    """One failing or erroring testcase, or the run itself when there is none.

    `pin` names the pin a failed fetch of dbt's files names, `revision` the
    revision it was read at and `failure` which exception said so, and
    `finding` one finding a dbt check wrote; `classify` sets them.
    """

    test_id: str
    kind: str
    message: str
    text: str
    pin: str = ""
    revision: str = ""
    failure: str = ""
    finding: str = ""

    @property
    def key(self) -> str:
        """The de-duplication key: the id, plus the news when the id hides it."""

        if self.pin:
            prefix = "mismatch" if self.failure == "PinMismatch" else "fetch"
            return f"{prefix}::{self.pin}@{self.revision}"
        if self.finding:
            return f"{self.test_id}::{self.finding}"
        name = self.test_id.rsplit("::", 1)[-1]
        bare = name.split("[", 1)[0]
        pattern = _DETAIL.get(bare)
        if pattern is None:
            return self.test_id
        found = pattern.search(self.message)
        detail = found.group(1) if found else "<unparsed>"
        return f"{self.test_id}::{detail}"

    @property
    def short_name(self) -> str:
        return self.test_id.rsplit("::", 1)[-1]


@dataclass(frozen=True)
class Plan:
    """What a run's reds mean against the issues already open."""

    new: tuple[Red, ...]
    tracked: tuple[tuple[Red, int], ...]

    @property
    def files_an_issue(self) -> bool:
        return bool(self.new)


def parse_junit(path: Path) -> list[Red]:
    """Every failing or erroring testcase in a junit file, in document order.

    A missing file, an unparseable one, or one with nothing red in it yields the
    single fail-closed `Red` under `NO_RESULTS_KEY`: the step was red, so
    something has to be filed, and "pytest reported no failure" is the report.
    """

    if not path.is_file():
        return [_no_results(f"no junit file at {path}: pytest did not get as far as writing one")]
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        return [_no_results(f"junit file at {path} is not well-formed XML: {exc}")]

    reds: list[Red] = []
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        test_id = f"{classname}::{name}" if classname else name
        for kind in ("failure", "error"):
            node = case.find(kind)
            if node is not None:
                reds.append(
                    Red(test_id, kind, node.get("message", "") or "", (node.text or "").strip())
                )
    if not reds:
        return [_no_results("the step failed but no testcase in the junit file reports a failure or an error")]
    return reds


def _no_results(why: str) -> Red:
    return Red(NO_RESULTS_KEY, "run", why, "")


def classify(reds: Sequence[Red], run: str) -> list[Red]:
    """`reds`, each failed fetch of dbt's files given its pin and, in the dbt
    run, each check's findings one red apiece."""

    found: list[Red] = []
    for red in reds:
        fetch = _FETCH.search(red.message)
        findings = _FINDING_LINE.findall(red.message) if run == "dbt-newest" else []
        if fetch:
            found.append(replace(
                red, failure=fetch.group(1), pin=fetch.group(2), revision=fetch.group(3),
                message=fetch.group(0).strip().rstrip('"'),
            ))
        elif findings:
            found.extend(replace(red, finding=finding) for finding in findings)
        else:
            found.append(red)
    return found


def label_of(red: Red, run: str) -> str:
    """`DBT_LABEL` for every red of the dbt run and a failed fetch of dbt's
    files in either run; `LABEL` for the rest."""

    return DBT_LABEL if run == "dbt-newest" or red.pin else LABEL


def open_issue_keys(issues: Sequence[dict[str, object]]) -> dict[str, int]:
    """Key -> issue number, read from the marker lines in every open body.

    The lowest issue number wins a key that appears in two bodies, so the
    tracked line points at the issue that was filed first.
    """

    keys: dict[str, int] = {}
    for issue in sorted(issues, key=lambda i: int(str(i.get("number", 0)))):
        number = int(str(issue.get("number", 0)))
        body = str(issue.get("body") or "")
        for found in _KEY_LINE.findall(body):
            keys.setdefault(found, number)
    return keys


def plan(reds: Sequence[Red], open_keys: dict[str, int]) -> Plan:
    """The new reds and the tracked ones, each key once: a failed fetch stops
    every test that reads the file, and is one red."""

    unique = list({r.key: r for r in reversed(reds)}.values())[::-1]
    new = tuple(r for r in unique if r.key not in open_keys)
    tracked = tuple((r, open_keys[r.key]) for r in unique if r.key in open_keys)
    return Plan(new, tracked)


def title(reds: Sequence[Red], upstream_sha: str, label: str = LABEL) -> str:
    """`type(scope): summary`, at most `_TITLE_MAX` characters. A count
    counts failing tests, not the keys they hold: a dbt check that writes
    several findings is several reds and one check (#303)."""

    if label == DBT_LABEL:
        where, scope, many = "dbt's newest spelling", "dbt", "checks"
    else:
        where = f"{UPSTREAM}@{upstream_sha[:7]}" if upstream_sha else f"{UPSTREAM}@main"
        scope, many = "upstream", "tests"
    first = reds[0]
    tests = {red.test_id for red in reds}
    if first.pin:
        how = "did not match its pin" if first.failure == "PinMismatch" else "could not be read"
        summary = f"dbt's published file for the pin {first.pin} {how}"
    elif first.kind == "run":
        summary = f"{where} failed before pytest reported a test"
    elif len(tests) == 1:
        summary = f"{where} fails {first.short_name}"
    else:
        summary = f"{where} fails {len(tests)} {many}, first {first.short_name}"
    full = f"test({scope}): {summary}"
    # Cut, never elided: `...` reads as a trailing period to the title rule,
    # and the body carries the whole id anyway.
    return full[:_TITLE_MAX].rstrip(" .")


def _range_line(upstream_sha: str, last_green_sha: str) -> str:
    if not upstream_sha:
        return "- upstream commit: unknown (the resolve step did not produce one)"
    commit = f"- upstream commit: [`{upstream_sha[:7]}`](https://github.com/{UPSTREAM}/commit/{upstream_sha})"
    if not last_green_sha:
        return (
            commit
            + "\n- since last green: no green run of this workflow is on record, so the "
            "range cannot be named. Nothing is inferred in its place."
        )
    if last_green_sha == upstream_sha:
        return (
            commit
            + "\n- since last green: the SAME upstream commit was green on the last run. "
            "Upstream did not move; look at this tree and at the run environment first."
        )
    compare = f"https://github.com/{UPSTREAM}/compare/{last_green_sha}...{upstream_sha}"
    return commit + f"\n- since last green: [`{last_green_sha[:7]}...{upstream_sha[:7]}`]({compare})"


def body(the_plan: Plan, upstream_sha: str, last_green_sha: str, run_url: str) -> str:
    """The issue body: what failed, where upstream stands, and the keys."""

    lines = [
        FEEDS_LINE,
        "",
        "Red-only run of `tests/test_upstream_contract.py` and `tests/test_dex_bridge.py` "
        f"against `{UPSTREAM}` `main`. Filed by `scripts/file_upstream_red.py`; see #74.",
        "",
        _range_line(upstream_sha, last_green_sha),
        f"- run: {run_url}",
        "",
        "Whose red this is - a contract moved upstream, or this format leaned on an "
        "unpromised behaviour - is decided per red by the owner, not by this job.",
    ]
    return _sections(lines, the_plan)


def dbt_body(the_plan: Plan, run: str, revisions: dict[str, dict[str, str]], upstream_sha: str, run_url: str) -> str:
    """The body of an issue under `DBT_LABEL`: what failed, at which of
    dbt's revisions, and the keys."""

    if run == "dbt-newest":
        what = ("Red-only run of `tests/test_dbt_spelling.py`, `tests/test_dbt_spelling_writes.py` and "
                "`tests/test_dex_bridge.py` against the newest of dbt's published files. "
                "Filed by `scripts/file_upstream_red.py`; see #257.")
        where = _revision_lines(revisions)
    else:
        what = ("The red-only run against `exmergo/dex` `main` could not read dbt's pinned schemas, "
                "which `tests/test_dex_bridge.py` validates each edit against. That is not "
                "exmergo/dex's red (#256, comment 7562348618). Filed by `scripts/file_upstream_red.py`; see #257.")
        # A dispatch may read dbt at revisions of its choosing, to force this
        # red; a scheduled run reads the pins.
        pins = ["- dbt's revisions: the pins in `registries/dbt-spelling.yml`"]
        where = [*(_revision_lines(revisions) if revisions else pins), _range_line(upstream_sha, "").split("\n")[0]]
    lines = [
        FEEDS_LINE, "", what, "", *where, f"- run: {run_url}", "",
        "Each red here is a case the owner rules on this issue, on a session's proposal "
        "(#250, decision 3). A pin moves in the change that applies the ruling, to the "
        "revision the red was read at (#250, ruling 8.3).",
    ]
    return _sections(lines, the_plan)


def _revision_lines(revisions: dict[str, dict[str, str]]) -> list[str]:
    """Each pin's revision read, beside the one it is pinned at."""

    if not revisions:
        return ["- dbt's revisions: unknown (the run resolved none). Nothing is inferred in their place."]
    lines = []
    for name, at in sorted(revisions.items()):
        read, pinned = at.get("revision", "?"), at.get("pinned", "?")
        moved = "the pin's own" if read == pinned else f"pinned at `{pinned}`"
        lines.append(f"- `{name}`: {at.get('repository', '?')} at `{read}`, {moved}")
    return lines


def _sections(lines: list[str], the_plan: Plan) -> str:
    """`lines`, then each new red and each tracked one.

    A body over `BODY_MAX` bytes is written again without the full reports and
    with each headline cut, saying so, since GitHub would refuse it and every
    key it carries is what the next run reads back (#302). One still over the
    limit is refused by `gh`, and the run ends red saying so.
    """

    full = _render(lines, the_plan, reports=True)
    if len(full.encode("utf-8")) <= BODY_MAX:
        return full
    return _render(lines, the_plan, reports=False)


def _render(lines: list[str], the_plan: Plan, reports: bool) -> str:
    omitted = [] if reports else [
        "",
        "The full reports are left out, and each headline is cut to its first line: whole, "
        f"this body measured over the {BODY_MAX} bytes GitHub accepts. The run's log holds the reports.",
    ]
    lines = [*lines, *omitted, "", "## Failing assertions"]
    for red in the_plan.new:
        lines += _red_section(red, reports)
    if the_plan.tracked:
        lines += ["", "## Already tracked", ""]
        for red, number in the_plan.tracked:
            lines.append(f"- `{red.test_id}` is open as #{number}")
            lines.append(f"<!-- {KEY_MARKER} {red.key} -->")
    return "\n".join(lines) + "\n"


def _red_section(red: Red, reports: bool) -> list[str]:
    marker = f"<!-- {KEY_MARKER} {red.key} -->"
    if red.kind == "run":
        return ["", f"### the run itself ({red.message})", marker]
    heading = f"### `{red.test_id}` ({red.kind})"
    if red.pin or red.finding:
        headline = red.message if red.pin else red.finding
        return ["", heading, "", "```text", _cut(headline, reports), "```", marker]
    section = ["", heading, "", "```text", _cut(_headline(red), reports), "```"]
    if red.text and reports:
        section += ["", "<details><summary>full report</summary>", "", "```text", red.text, "```", "", "</details>"]
    section.append(marker)
    return section


def _cut(headline: str, reports: bool) -> str:
    """`headline` whole, or, in a body that leaves the reports out, its first
    line at most `HEADLINE_MAX` characters."""

    if reports:
        return headline
    return (headline.splitlines() or [""])[0][:HEADLINE_MAX]


def _headline(red: Red) -> str:
    """The line worth reading first.

    A collection error's junit `message` is the bare words "collection failure";
    the news is the last `E ` line of its report (measured on #91: the message
    said nothing, the report named the missing module). Assertion failures
    already carry the whole message.
    """

    e_lines = [line[1:].strip() for line in red.text.splitlines() if line.startswith("E ")]
    if red.kind == "error" and e_lines:
        return e_lines[-1]
    return red.message.strip()


def _gh(argv: Sequence[str]) -> str:
    result = subprocess.run(["gh", *argv], capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"gh {' '.join(argv)} failed ({result.returncode}):\n{result.stderr}")
    return result.stdout


def create_labels(gh: GhRunner, label: str = LABEL) -> list[str]:
    """The `--label` values for `gh issue create`: `label`, plus `AREA_LABEL`
    when the repository is read to have it.

    `gh issue create` refuses a label the repository lacks, and refuses the
    whole issue with it. So the area label is checked first and left off when
    it is absent, when the read fails, or when the read comes back empty (an
    empty answer is also what a blind read returns, and leaving the label off
    costs a label where passing it would cost the issue). Each of those says
    so as a workflow warning, so the run summary shows what the issue lacks.
    """

    try:
        names = {str(entry.get("name", "")) for entry in
                 json.loads(gh(["label", "list", "--limit", "1000", "--json", "name"]))}
    except (SystemExit, ValueError, AttributeError, TypeError) as exc:
        # SystemExit: `_gh` on a failed call. ValueError: not JSON. TypeError
        # and AttributeError: JSON that is not a list of objects (`null`, `5`,
        # `[1]`). Each one costs the label, none the issue.
        print(f"::warning::could not read this repository's labels, so the issue is filed "
              f"without {AREA_LABEL}: {exc}", file=sys.stderr)
        return [label]
    if AREA_LABEL not in names:
        print(f"::warning::label {AREA_LABEL} does not exist in this repository "
              f"({len(names)} labels read), so the issue is filed without it", file=sys.stderr)
        return [label]
    return [label, AREA_LABEL]


def _revisions(path: Path | None) -> dict[str, dict[str, str]]:
    """The revisions the dbt run read, or none when it resolved none."""

    if path is None or not path.is_file():
        return {}
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def main(argv: Sequence[str] | None = None, gh: GhRunner = _gh) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--junit", required=True, type=Path)
    parser.add_argument("--run", choices=RUNS, default="upstream-main")
    parser.add_argument("--upstream-sha", default="")
    parser.add_argument("--last-green-sha", default="")
    parser.add_argument("--revisions", type=Path, help="the dbt run's resolved revisions")
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--dry-run", action="store_true", help="render, file nothing")
    args = parser.parse_args(argv)

    reds = classify(parse_junit(args.junit), args.run)
    failed = []
    for label in (LABEL, DBT_LABEL):
        mine = [red for red in reds if label_of(red, args.run) == label]
        if not mine:
            continue
        # Each label on its own: a `gh` call refused for one label must not
        # cost the other its issue. The run says which failed, and fails.
        try:
            _file(label, mine, args, gh)
        except SystemExit as exc:
            print(f"::error::filing under {label} failed: {exc}", file=sys.stderr)
            failed.append(label)
    return 1 if failed else 0


def _file(label: str, reds: Sequence[Red], args: argparse.Namespace, gh: GhRunner) -> None:
    """One issue under `label` for what in `reds` is not open under it, or nothing."""

    open_issues = json.loads(
        gh(["issue", "list", "--state", "open", "--label", label, "--limit", "200",
            "--json", "number,body"])
    )
    the_plan = plan(reds, open_issue_keys(open_issues))
    for red, number in the_plan.tracked:
        print(f"already tracked under {label}: {red.key} -> #{number}", file=sys.stderr)
    if not the_plan.files_an_issue:
        print(f"every red under {label} is already open; filing nothing", file=sys.stderr)
        return

    # Titled by what is NEW, not by whatever pytest listed first: a tracked red
    # ahead of a new one in the file would otherwise name an issue about the
    # wrong test.
    issue_title = title(the_plan.new, args.upstream_sha, label)
    if label == DBT_LABEL:
        issue_body = dbt_body(the_plan, args.run, _revisions(args.revisions), args.upstream_sha, args.run_url)
    else:
        issue_body = body(the_plan, args.upstream_sha, args.last_green_sha, args.run_url)
    if args.dry_run:
        print(issue_title)
        print(issue_body)
        return
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as handle:
        handle.write(issue_body)
        body_path = handle.name
    label_args = [arg for name in create_labels(gh, label) for arg in ("--label", name)]
    url = gh(["issue", "create", "--title", issue_title, *label_args, "--body-file", body_path])
    print(f"filed: {url.strip()}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
