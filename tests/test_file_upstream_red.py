# Copyright 2026 David Anaya
# SPDX-License-Identifier: Apache-2.0
"""The filer behind the red-only run against `exmergo/dex` main (#74).

Runs in the engine-free control: nothing here needs dex-core, pytest's junit
output is the input, and `gh` is a callable handed in. What is proved:

- the de-duplication key carries the news when the test id hides it, and only
  then (the coverage guard's contract name; a parametrised id already does);
- each name `_DETAIL` is keyed by is a test `tests/test_upstream_contract.py`
  defines, read with `ast` since that file imports the engine, and the cases
  here read the guard's name from `_DETAIL` (#249, ruling 1.5);
- a run whose reds are all open files nothing, and one new key files once;
- the fail-closed arm: a red step with no junit, or a junit with no red in it,
  is filed rather than swallowed;
- the generated title passes the repository's own title rule, judged by the
  vendored checker rather than by a second copy of its numbers;
- both arms of the "since last green" line, because a range this job cannot
  name must say so rather than invent one;
- the issue arrives with `area:ci` beside `upstream:dex` and opens with a
  `Feeds:` line, while de-duplication reads `upstream:dex` alone, and a
  repository without `area:ci` still gets its issue (#206);
- the dbt run's reds (#257): each files under `upstream:dbt`, de-duplicated
  against that label alone; a failure to fetch dbt's files is one key per pin,
  from either run, and goes to `upstream:dbt` from the `upstream main` run
  too (#256, comment 7562348618); each finding a dbt check writes is a key of
  its own, read in the form `scripts/dbt_spelling.py` writes it;
- a dbt red's title counts its failing checks, not the findings they wrote
  (#303);
- a body over GitHub's limit, measured in UTF-8 bytes, is filed without its
  full reports and with every key, and one under it keeps them (#302).
"""

from __future__ import annotations

import ast
import importlib.util
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # A frozen dataclass under `from __future__ import annotations` resolves
    # its field types through `sys.modules[cls.__module__]`; a module executed
    # from a spec without being registered there fails at class creation.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


filer = _load("file_upstream_red")
titles = _load("check_pr_title")
dbt_spelling = _load("dbt_spelling")

#: The coverage guard's name, read from `_DETAIL` rather than written again, so
#: a rename there reaches every case below (#249, ruling 1.5).
(GUARD,) = filer._DETAIL


def test_each_name_detail_keys_is_a_test_the_contract_file_defines():
    """`_DETAIL` is keyed by a name `tests/test_upstream_contract.py` sets (#249,
    ruling 1.5). A rename there leaves `_DETAIL.get` returning `None`, and a red
    is keyed by its test id alone, which absorbs a second new contract into the
    issue already open. That file imports the engine, so it is read with `ast`
    here, and this runs where the engine is absent."""

    source = (REPO_ROOT / "tests" / "test_upstream_contract.py").read_text(encoding="utf-8")
    defined = {
        node.name
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    }
    assert defined, "no test function read out of tests/test_upstream_contract.py"
    missing = sorted(set(filer._DETAIL) - defined)
    assert not missing, f"_DETAIL keys tests the contract file does not define: {missing}"


SHA_A = "2be745c6f2e5a4b743b11fe14048c7601be669f2"
SHA_B = "0123456789abcdef0123456789abcdef01234567"

#: The shape pytest 8.4.1 writes under `-o junit_family=xunit2`, taken from a
#: real run rather than typed from memory: `message` carries the whole
#: assertion text, the element text carries the report.
_JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests"><testsuite name="pytest" errors="0" failures="{failures}" tests="4">
{cases}
</testsuite></testsuites>
"""

_OK = '<testcase classname="tests.test_dex_bridge.TestX" name="test_ok" time="0.001" />'


def _guard_case(contracts: str) -> str:
    return (
        f'<testcase classname="tests.test_upstream_contract" name="{GUARD}" time="0.001">'
        '<failure message="AssertionError: dex-core ships conformance contracts this format '
        f"neither implements nor declines: {contracts}. Mix one in, or add it to _DECLINED "
        'with the reason.&#10;assert not [...]">E   AssertionError: ...</failure></testcase>'
    )


def _param_case(param: str) -> str:
    return (
        f'<testcase classname="tests.test_dex_bridge" name="test_param[{param}]" time="0.001">'
        f"<failure message=\"AssertionError: assert '{param}' == 'a'\">report</failure></testcase>"
    )


def _error_case() -> str:
    return (
        '<testcase classname="" name="test_dex_bridge" time="0.000">'
        '<error message="collection failure">ImportError while importing test module\n'
        "Traceback:\ntests/x.py:51: in &lt;module&gt;\n    import exmergo_dex_core.adapters.conformance\n"
        "E   ModuleNotFoundError: No module named 'exmergo_dex_core.adapters.conformance'</error>"
        "</testcase>"
    )


def _write(tmp_path: Path, *cases: str) -> Path:
    path = tmp_path / "junit.xml"
    path.write_text(_JUNIT.format(failures=len(cases), cases="\n".join(cases)), encoding="utf-8")
    return path


class TestParsing:
    def test_failures_and_collection_errors_are_both_read(self, tmp_path):
        """A collection error interrupts the whole run and is the ONLY testcase
        pytest writes for it. Reading `failure` alone would see an empty run."""

        reds = filer.parse_junit(_write(tmp_path, _OK, _param_case("b"), _error_case()))
        assert [(r.test_id, r.kind) for r in reds] == [
            ("tests.test_dex_bridge::test_param[b]", "failure"),
            ("test_dex_bridge", "error"),
        ]

    def test_a_passing_case_is_not_a_red(self, tmp_path):
        reds = filer.parse_junit(_write(tmp_path, _OK, _param_case("b")))
        assert len(reds) == 1


class TestTheKey:
    def test_the_coverage_guard_key_carries_the_contract_name(self, tmp_path):
        """The collision #74's review measured: one id, two upstream events."""

        first = filer.parse_junit(_write(tmp_path, _guard_case("['SemanticCatalogContract']")))[0]
        second = filer.parse_junit(
            _write(tmp_path, _guard_case("['SemanticCatalogSourceContract']"))
        )[0]
        assert first.test_id == second.test_id, "same id is the premise"
        assert first.key != second.key
        assert first.key.endswith("::['SemanticCatalogContract']")

    def test_the_stale_arm_of_the_guard_is_read_too(self):
        red = filer.Red(
            f"tests.test_upstream_contract::{GUARD}",
            "failure",
            "AssertionError: _DECLINED names contracts dex-core no longer ships: ['Gone']. A "
            "decline that outlived its contract is an allowance with nothing behind it",
            "",
        )
        assert red.key.endswith("::['Gone']")

    def test_an_unparsed_guard_message_still_keys_rather_than_raising(self):
        red = filer.Red(f"x::{GUARD}", "failure", "something else entirely", "")
        assert red.key == f"x::{GUARD}::<unparsed>"

    def test_any_other_test_is_keyed_on_its_id_alone(self, tmp_path):
        """Parametrised ids already carry the parameter; adding a detail table
        entry for them would be a second copy of what pytest wrote."""

        red = filer.parse_junit(_write(tmp_path, _param_case("b")))[0]
        assert red.key == "tests.test_dex_bridge::test_param[b]"
        other = filer.parse_junit(_write(tmp_path, _param_case("c")))[0]
        assert other.key != red.key


class TestFailClosed:
    def test_a_missing_junit_file_is_filed_not_swallowed(self, tmp_path):
        reds = filer.parse_junit(tmp_path / "absent.xml")
        assert [r.key for r in reds] == [filer.NO_RESULTS_KEY]
        assert "absent.xml" in reds[0].message

    def test_a_junit_with_nothing_red_in_it_is_filed_too(self, tmp_path):
        """The step was red or this script would not run; a file saying
        "all green" is then a report about the step, not about the tests."""

        reds = filer.parse_junit(_write(tmp_path, _OK))
        assert [r.key for r in reds] == [filer.NO_RESULTS_KEY]

    def test_malformed_xml_is_filed(self, tmp_path):
        path = tmp_path / "junit.xml"
        path.write_text("<testsuites><unclosed", encoding="utf-8")
        assert filer.parse_junit(path)[0].key == filer.NO_RESULTS_KEY

    def test_the_no_results_key_holds_no_sha(self):
        """Keyed on the sha, a persistent install failure would file daily."""

        assert SHA_A[:7] not in filer.NO_RESULTS_KEY


def _issue(number: int, *keys: str) -> dict[str, object]:
    lines = [f"<!-- {filer.KEY_MARKER} {k} -->" for k in keys]
    return {"number": number, "body": "prose\n" + "\n".join(lines) + "\n"}


class TestDeDuplication:
    def test_open_bodies_are_read_back_by_marker(self):
        keys = filer.open_issue_keys([_issue(7, "a::b"), _issue(9, "c::d", "a::b")])
        assert keys == {"a::b": 7, "c::d": 9}, "the earliest issue owns a repeated key"

    def test_a_body_without_markers_tracks_nothing(self):
        assert filer.open_issue_keys([{"number": 3, "body": "hand-written, no keys"}]) == {}
        assert filer.open_issue_keys([{"number": 4, "body": None}]) == {}

    def test_all_reds_open_files_nothing(self, tmp_path):
        reds = filer.parse_junit(_write(tmp_path, _param_case("b")))
        the_plan = filer.plan(reds, {reds[0].key: 12})
        assert not the_plan.files_an_issue
        assert the_plan.tracked == ((reds[0], 12),)

    def test_a_key_with_spaces_survives_the_round_trip_through_a_body(self, tmp_path):
        """Two contracts arriving together give a key holding a space
        (`['A', 'B']`). The live proof only ever wrote keys without one, so the
        marker regex's lazy match is shown here to read the whole key back."""

        reds = filer.parse_junit(
            _write(tmp_path, _guard_case("['SemanticCatalogContract', 'SemanticCatalogSourceContract']"))
        )
        assert " " in reds[0].key
        text = filer.body(filer.plan(reds, {}), SHA_A, "", "u")
        assert filer.open_issue_keys([{"number": 1, "body": text}]) == {reds[0].key: 1}

    def test_one_new_key_files_once_and_names_the_tracked_ones(self, tmp_path):
        reds = filer.parse_junit(_write(tmp_path, _param_case("b"), _param_case("c")))
        the_plan = filer.plan(reds, {reds[0].key: 12})
        assert the_plan.files_an_issue
        assert the_plan.new == (reds[1],)
        text = filer.body(the_plan, SHA_A, "", "https://run")
        assert "is open as #12" in text
        # Every key of the run rides in the new body, tracked ones included, so
        # the red stays de-duplicated after the older issue closes.
        assert text.count(filer.KEY_MARKER) == 2


class TestTheRendering:
    @pytest.mark.parametrize(
        "cases",
        [
            (_guard_case("['SemanticCatalogSourceContract']"),),
            (_param_case("b"), _param_case("c")),
            (_error_case(),),
            (),
        ],
        ids=["guard", "two", "collection-error", "no-results"],
    )
    def test_the_title_passes_the_repository_title_rule(self, tmp_path, cases):
        """Judged by `scripts/check_pr_title.py`, whose cap and type list are the
        rule; a copy of those numbers here would be the stale one."""

        reds = filer.parse_junit(_write(tmp_path, *cases))
        text = filer.title(reds, SHA_A)
        assert titles.judge(text) == [], text
        assert text.startswith("test(upstream): exmergo/dex@2be745c")

    def test_a_long_test_name_is_trimmed_rather_than_refused(self):
        red = filer.Red("tests.x::" + "a" * 150, "failure", "m", "")
        text = filer.title([red], SHA_A)
        assert len(text) == 100
        assert titles.judge(text) == [], text

    def test_no_sha_names_the_branch_rather_than_a_blank(self):
        red = filer.Red("tests.x::test_y", "failure", "m", "")
        assert "exmergo/dex@main fails test_y" in filer.title([red], "")

    def test_the_body_quotes_the_assertion_and_links_the_commit(self, tmp_path):
        reds = filer.parse_junit(_write(tmp_path, _guard_case("['SemanticCatalogSourceContract']")))
        text = filer.body(filer.plan(reds, {}), SHA_A, "", "https://run/1")
        assert "neither implements nor declines: ['SemanticCatalogSourceContract']" in text
        assert f"https://github.com/exmergo/dex/commit/{SHA_A}" in text
        assert "https://run/1" in text
        assert f"<!-- {filer.KEY_MARKER} {reds[0].key} -->" in text

    def test_the_range_has_three_arms_and_none_of_them_guesses(self):
        empty = filer.plan([], {})
        unknown = filer.body(empty, SHA_A, "", "u")
        assert "no green run of this workflow is on record" in unknown
        assert "compare" not in unknown
        same = filer.body(empty, SHA_A, SHA_A, "u")
        assert "SAME upstream commit" in same
        moved = filer.body(empty, SHA_B, SHA_A, "u")
        assert f"https://github.com/exmergo/dex/compare/{SHA_A}...{SHA_B}" in moved

    def test_a_collection_error_is_headlined_by_its_last_e_line(self, tmp_path):
        """Measured on #91: junit's message for a collection error is the bare
        words "collection failure", and the missing module is in the report."""

        reds = filer.parse_junit(_write(tmp_path, _error_case()))
        text = filer.body(filer.plan(reds, {}), SHA_A, "", "u")
        assert (
            "```text\nModuleNotFoundError: No module named "
            "'exmergo_dex_core.adapters.conformance'\n```"
        ) in text

    def test_no_upstream_sha_is_said_rather_than_linked(self):
        text = filer.body(filer.plan([], {}), "", SHA_A, "u")
        assert "upstream commit: unknown" in text
        assert "github.com/exmergo/dex/commit/" not in text


#: The labels a repository carrying both of the filer's labels answers with.
#: Written as literals rather than read off the module, so a test naming
#: `area:ci` is red against a filer that has never heard of it (#206).
_BOTH_LABELS = ["bug", "upstream:dex", "area:ci", "area:docs"]


def _labels_of(argv: Sequence[str]) -> list[str]:
    """Every value passed to `--label`, in order."""

    return [argv[i + 1] for i, arg in enumerate(argv) if arg == "--label"]


class TestTheFeedsLine:
    """Every issue here opens with a `Feeds:` line (#206)."""

    @pytest.mark.parametrize(
        "cases",
        [(_param_case("b"),)],
        ids=["failure"],
    )
    def test_the_body_opens_with_feeds_then_a_blank_line(self, tmp_path, cases):
        reds = filer.parse_junit(_write(tmp_path, *cases))
        lines = filer.body(filer.plan(reds, {}), SHA_A, "", "u").splitlines()
        assert lines[0] == "Feeds: none (chore)"
        assert lines[1] == ""
        assert lines[2].startswith("Red-only run of "), "the body as it was follows unchanged"

    def test_the_feeds_line_is_not_read_back_as_a_key(self, tmp_path):
        reds = filer.parse_junit(_write(tmp_path, _param_case("b")))
        text = filer.body(filer.plan(reds, {}), SHA_A, "", "u")
        assert filer.open_issue_keys([{"number": 1, "body": text}]) == {reds[0].key: 1}


class TestMain:
    """The thin layer: which `gh` calls happen, with what."""

    def _gh(self, open_issues: list[dict[str, object]], labels: list[str] | None = None,
            label_read_fails: bool = False):
        calls: list[list[str]] = []
        present = _BOTH_LABELS if labels is None else labels

        def fake(argv):
            calls.append(list(argv))
            if argv[:2] == ["issue", "list"]:
                return json.dumps(open_issues)
            if argv[:2] == ["label", "list"]:
                if label_read_fails:
                    # The shape `_gh` gives every failing call.
                    raise SystemExit("gh label list failed (1):\nHTTP 403")
                return json.dumps([{"name": n} for n in present])
            if argv[:2] == ["issue", "create"]:
                return "https://github.com/o/r/issues/99\n"
            raise AssertionError(f"unexpected gh call: {argv}")

        return fake, calls

    def _create(self, calls: list[list[str]]) -> list[str]:
        create = [c for c in calls if c[:2] == ["issue", "create"]]
        assert len(create) == 1, calls
        return create[0]

    def test_a_new_red_creates_one_labelled_issue(self, tmp_path):
        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([])
        rc = filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        assert rc == 0
        create = self._create(calls)
        assert filer.LABEL in create
        body_file = Path(create[create.index("--body-file") + 1])
        assert filer.KEY_MARKER in body_file.read_text(encoding="utf-8")

    def test_the_created_issue_carries_upstream_dex_and_area_ci(self, tmp_path):
        """#203 arrived with `upstream:dex` alone and had `area:ci` added by hand."""

        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([])
        filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        assert _labels_of(self._create(calls)) == ["upstream:dex", "area:ci"]

    def test_the_filed_body_opens_with_the_feeds_line(self, tmp_path):
        """Read off the file `gh` is handed, not off `body()`: the line has to
        arrive in the issue, not only in the function that writes it."""

        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([])
        filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        create = self._create(calls)
        text = Path(create[create.index("--body-file") + 1]).read_text(encoding="utf-8")
        assert text.startswith("Feeds: none (chore)\n\nRed-only run of ")

    def test_a_repository_without_area_ci_still_gets_the_issue(self, tmp_path, capsys):
        """A label missing from the repository must not cost the red its issue,
        and the run log must say the label was left off.

        The match is exact and case-sensitive on purpose: `AREA:CI` is not
        taken as present. A wrong miss costs a label and warns; a wrong hit
        could cost the issue."""

        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([], labels=["upstream:dex", "area:cii", "AREA:CI"])
        rc = filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        assert rc == 0
        assert _labels_of(self._create(calls)) == ["upstream:dex"]
        err = capsys.readouterr().err
        assert "::warning::" in err and "area:ci" in err and "does not exist" in err

    def test_a_failed_label_read_still_files_and_says_so(self, tmp_path, capsys):
        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([], label_read_fails=True)
        rc = filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        assert rc == 0
        assert _labels_of(self._create(calls)) == ["upstream:dex"]
        err = capsys.readouterr().err
        assert "::warning::" in err and "area:ci" in err and "HTTP 403" in err

    @pytest.mark.parametrize("answer", ["null", "5", "{}", "not json"])
    def test_a_label_answer_that_is_not_a_list_of_labels_still_files(self, answer, capsys):
        """Found by the cold review of #207: `null` and `5` raised TypeError
        out of the label read, and the red lost its issue."""

        assert filer.create_labels(lambda argv: answer) == ["upstream:dex"]
        assert "::warning::" in capsys.readouterr().err

    def test_an_empty_label_list_is_not_read_as_present(self, tmp_path, capsys):
        """Empty and blind are the same input: an empty answer leaves the label
        off, which costs a label, rather than passing it and costing the issue."""

        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([], labels=[])
        filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        assert _labels_of(self._create(calls)) == ["upstream:dex"]
        assert "::warning::" in capsys.readouterr().err

    def test_the_title_names_the_new_red_not_the_tracked_one_listed_first(self, tmp_path):
        """pytest lists the tracked red first here; the issue is about the other."""

        junit = _write(tmp_path, _param_case("b"), _param_case("c"))
        tracked_key = filer.parse_junit(junit)[0].key
        fake, calls = self._gh([_issue(5, tracked_key)])
        filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        create = [c for c in calls if c[:2] == ["issue", "create"]][0]
        assert create[create.index("--title") + 1].endswith("fails test_param[c]")

    def test_an_open_red_creates_nothing(self, tmp_path):
        junit = _write(tmp_path, _param_case("b"))
        key = filer.parse_junit(junit)[0].key
        fake, calls = self._gh([_issue(5, key)])
        rc = filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        assert rc == 0
        assert [c[:2] for c in calls] == [["issue", "list"]]

    def test_the_list_reads_only_open_issues_with_the_label(self, tmp_path):
        """A closed issue must not absorb a returning red."""

        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([])
        filer.main(["--junit", str(junit), "--run-url", "u", "--dry-run"], gh=fake)
        listing = calls[0]
        assert "--state" in listing and listing[listing.index("--state") + 1] == "open"
        # `upstream:dex` alone: `gh issue list` ANDs repeated labels, so adding
        # `area:ci` here would stop a hand-filed `upstream:dex` red counting.
        assert _labels_of(listing) == ["upstream:dex"]

    def test_the_list_stays_on_upstream_dex_alone_when_filing(self, tmp_path):
        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([])
        filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        listing = [c for c in calls if c[:2] == ["issue", "list"]]
        assert [_labels_of(c) for c in listing] == [["upstream:dex"]]

    def test_dry_run_files_nothing(self, tmp_path, capsys):
        junit = _write(tmp_path, _param_case("b"))
        fake, calls = self._gh([])
        filer.main(["--junit", str(junit), "--run-url", "u", "--dry-run"], gh=fake)
        assert [c[:2] for c in calls] == [["issue", "list"]]
        assert "test(upstream):" in capsys.readouterr().out


# --- The dbt run, and dbt's files in the upstream main run (#257) ------------------

_FINDINGS = ["$.models[]: 'x_new' is allowed by latest, and is on neither list", "$.models[]: 'y_new' is allowed by latest_fusion, and is on neither list"]


def _findings_case() -> str:
    """A dbt check's failure, its message as pytest 8.4.1 writes an assertion
    whose message is `dbt_spelling.report(...)` (read off a local run against
    dbt-jsonschema `a9ba3c2`), built with that function, so the form the
    filer reads is the form the checks write."""

    message = f"AssertionError: {dbt_spelling.report(_FINDINGS)}".replace("\n", "\n  ")
    message += "\nassert [...] == []"
    return (
        '<testcase classname="tests.test_dbt_spelling" name="test_read_side" time="0.001">'
        f'<failure message="{_escape(message)}">E   AssertionError: ...</failure></testcase>'
    )


def _fetch_case(name: str, exception: str = "FetchFailed", pin: str = "latest_fusion") -> str:
    """A test a failed fetch stopped, as a fixture's teardown error (read off a
    local run of `tests/test_dex_bridge.py` against dbt-jsonschema `da8efc3`)."""

    message = (
        f'failed on teardown with "dbt_spelling.{exception}: pin \'{pin}\': dbt-labs/dbt-jsonschema '
        'schemas/latest_fusion/dbt_yml_files-latest-fusion.json at da8efc3: HTTP Error 404: Not Found"'
    )
    return (
        f'<testcase classname="tests.test_dex_bridge.TestX" name="{name}" time="0.001">'
        f'<error message="{_escape(message)}">E   dbt_spelling.{exception}: ...</error></testcase>'
    )


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace("\n", "&#10;")


def _by_label(open_issues: dict[str, list[dict[str, object]]]):
    """A `gh` that answers each `issue list` with the open issues of the label it names."""

    calls: list[list[str]] = []

    def fake(argv):
        calls.append(list(argv))
        if argv[:2] == ["issue", "list"]:
            return json.dumps(open_issues.get(argv[argv.index("--label") + 1], []))
        if argv[:2] == ["label", "list"]:
            return json.dumps([{"name": n} for n in [*_BOTH_LABELS, "upstream:dbt"]])
        if argv[:2] == ["issue", "create"]:
            return "https://github.com/o/r/issues/99\n"
        raise AssertionError(f"unexpected gh call: {argv}")

    return fake, calls


def _created(calls: list[list[str]]) -> dict[str, str]:
    """Each created issue's body, by its first label."""

    return {
        _labels_of(c)[0]: Path(c[c.index("--body-file") + 1]).read_text(encoding="utf-8")
        for c in calls if c[:2] == ["issue", "create"]
    }


class TestTheDbtRun:
    def test_each_finding_a_dbt_check_writes_is_a_key_of_its_own(self, tmp_path):
        """A second disagreement arriving while the first's issue is open is
        news: keyed on the test id it would be absorbed."""

        reds = filer.classify(filer.parse_junit(_write(tmp_path, _findings_case())), "dbt-newest")
        assert [r.key for r in reds] == [f"tests.test_dbt_spelling::test_read_side::{f}" for f in _FINDINGS]
        the_plan = filer.plan(reds, {reds[0].key: 31})
        assert the_plan.new == (reds[1],)
        text = filer.dbt_body(the_plan, "dbt-newest", {}, "", "u")
        assert f"```text\n{_FINDINGS[1]}\n```" in text and "is open as #31" in text

    def test_the_upstream_main_run_keys_a_check_on_its_id_alone(self, tmp_path):
        reds = filer.classify(filer.parse_junit(_write(tmp_path, _findings_case())), "upstream-main")
        assert [r.key for r in reds] == ["tests.test_dbt_spelling::test_read_side"]

    @pytest.mark.parametrize(
        ("exception", "prefix", "how"),
        [("FetchFailed", "fetch", "could not be read"), ("PinMismatch", "mismatch", "did not match its pin")],
    )
    def test_a_failed_fetch_is_one_key_per_pin_and_revision_however_many_tests_it_stopped(self, tmp_path, exception, prefix, how):
        """Keyed on the revision too, so an open red at one revision does not
        absorb a red at another (#278's cold review, finding 7)."""

        junit = _write(tmp_path, _fetch_case("test_a", exception), _fetch_case("test_b", exception), _fetch_case("test_c", exception, "latest"))
        reds = filer.classify(filer.parse_junit(junit), "upstream-main")
        the_plan = filer.plan(reds, {})
        assert [r.key for r in the_plan.new] == [f"{prefix}::latest_fusion@da8efc3", f"{prefix}::latest@da8efc3"]
        assert {filer.label_of(r, "upstream-main") for r in reds} == {"upstream:dbt"}
        assert filer.title(the_plan.new, "", "upstream:dbt").endswith(f"the pin latest_fusion {how}")

    def test_a_fetch_failure_in_upstream_main_files_under_upstream_dbt_and_the_rest_under_upstream_dex(self, tmp_path):
        """#256's ruling: a failed schema fetch there is not exmergo/dex's."""

        junit = _write(tmp_path, _param_case("b"), _fetch_case("test_a"))
        fake, calls = _by_label({})
        filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=fake)
        listings = [_labels_of(c) for c in calls if c[:2] == ["issue", "list"]]
        assert listings == [["upstream:dex"], ["upstream:dbt"]]
        created = _created(calls)
        assert set(created) == {"upstream:dex", "upstream:dbt"}
        assert "fetch::latest_fusion" in created["upstream:dbt"] and "fetch::" not in created["upstream:dex"]
        assert "the pins in `registries/dbt-spelling.yml`" in created["upstream:dbt"]

    def test_a_label_whose_filing_fails_costs_the_other_label_nothing(self, tmp_path, capsys):
        """#278's cold review, finding 9: each label is filed on its own, and
        the run fails when either did not."""

        junit = _write(tmp_path, _param_case("b"), _fetch_case("test_a"))
        fake, calls = _by_label({})

        def refusing(argv):
            if argv[:2] == ["issue", "create"] and "upstream:dex" in argv:
                raise SystemExit("gh issue create failed (1):\nHTTP 502")
            return fake(argv)

        rc = filer.main(["--junit", str(junit), "--upstream-sha", SHA_A, "--run-url", "u"], gh=refusing)
        assert rc == 1
        assert set(_created(calls)) == {"upstream:dbt"}
        assert "filing under upstream:dex failed" in capsys.readouterr().err

    def test_every_red_of_the_dbt_run_files_under_upstream_dbt_against_that_label_alone(self, tmp_path):
        """An open `upstream:dex` issue holding the same key absorbs nothing
        here: each label is de-duplicated on its own."""

        junit = _write(tmp_path, _param_case("b"))
        key = filer.parse_junit(junit)[0].key
        fake, calls = _by_label({"upstream:dex": [_issue(5, key)]})
        filer.main(["--run", "dbt-newest", "--junit", str(junit), "--run-url", "u"], gh=fake)
        assert [_labels_of(c) for c in calls if c[:2] == ["issue", "list"]] == [["upstream:dbt"]]
        create = [c for c in calls if c[:2] == ["issue", "create"]]
        assert len(create) == 1 and _labels_of(create[0]) == ["upstream:dbt", "area:ci"]

    def test_a_dbt_run_that_reached_no_test_is_filed_under_upstream_dbt(self, tmp_path):
        fake, calls = _by_label({})
        # The workflow's shape when its resolve step failed: no junit, and a
        # revisions file named that was never written.
        filer.main(["--run", "dbt-newest", "--junit", str(tmp_path / "absent.xml"),
                    "--revisions", str(tmp_path / "absent.json"), "--run-url", "u"], gh=fake)
        body = _created(calls)["upstream:dbt"]
        assert filer.NO_RESULTS_KEY in body and "the run resolved none" in body

    def test_a_dbt_title_passes_the_repository_title_rule_and_names_the_pin(self, tmp_path):
        reds = filer.classify(filer.parse_junit(_write(tmp_path, _fetch_case("test_a"))), "dbt-newest")
        text = filer.title(reds, "", "upstream:dbt")
        assert titles.judge(text) == [], text
        assert text == "test(dbt): dbt's published file for the pin latest_fusion could not be read"

    def test_the_dbt_body_names_each_revision_read_beside_its_pin(self):
        revisions = {
            "latest": {"repository": "dbt-labs/dbt-jsonschema", "revision": SHA_B, "pinned": SHA_A},
            "dbt-utils": {"repository": "dbt-labs/dbt-utils", "revision": "1.4.2", "pinned": "1.4.2"},
        }
        text = filer.dbt_body(filer.plan([], {}), "dbt-newest", revisions, "", "u")
        assert f"- `latest`: dbt-labs/dbt-jsonschema at `{SHA_B}`, pinned at `{SHA_A}`" in text
        assert "- `dbt-utils`: dbt-labs/dbt-utils at `1.4.2`, the pin's own" in text
        # The upstream main run names them too when a dispatch chose them,
        # rather than claiming it read the pins.
        dispatched = filer.dbt_body(filer.plan([], {}), "upstream-main", revisions, SHA_A, "u")
        assert f"at `{SHA_B}`, pinned at `{SHA_A}`" in dispatched and "the pins in" not in dispatched

    @pytest.mark.parametrize(
        ("cases", "summary"),
        [
            ((_findings_case(),), "fails test_read_side"),
            ((_findings_case(), _param_case("b")), "fails 2 checks, first test_read_side"),
        ],
        ids=["one check, two findings", "two checks, three findings"],
    )
    def test_a_dbt_title_counts_failing_checks_not_their_findings(self, tmp_path, cases, summary):
        """#303, ruled in comment 7859076691: each finding is a red of its
        own, and the title counted the reds and called them checks."""

        reds = filer.classify(filer.parse_junit(_write(tmp_path, *cases)), "dbt-newest")
        text = filer.title(filer.plan(reds, {}).new, "", "upstream:dbt")
        assert text == f"test(dbt): dbt's newest spelling {summary}"


#: GitHub's limit on an issue body, written as a literal rather than read off
#: `filer.BODY_MAX`: this stands in for GitHub, so a changed `BODY_MAX` is
#: red here rather than agreed with. Bytes, as #302's ruling measures.
_GITHUB_BODY_MAX = 65536

#: A character UTF-8 writes in three bytes, so a body can be under the limit
#: in characters and over it in bytes.
_WIDE = "\u2192"


def _wide_case(i: int) -> str:
    """A failure whose headline is two lines: the first long where `i` is odd,
    the second long where it is even, each written in `_WIDE`."""

    first = f"AssertionError: red {i} " + (_WIDE * 2000 if i % 2 else "reads short")
    message = first + ("" if i % 2 else "\nsecond line " + _WIDE * 2000)
    report = "\n".join(f"E   line {n} of the report of red {i}" for n in range(6))
    return (
        f'<testcase classname="tests.test_dbt_spelling_writes" name="test_round_trip[m{i}]" time="0.001">'
        f'<failure message="{_escape(message)}">{report}</failure></testcase>'
    )


class TestTheBodyLimit:
    """#302, ruled in comment 7859076448: a body GitHub would refuse cost the
    red its issue on every run while it stood."""

    def test_a_body_over_the_limit_files_one_issue_holding_every_key(self, tmp_path, monkeypatch):
        junit = _write(tmp_path, *(_wide_case(i) for i in range(24)))
        reds = filer.parse_junit(junit)
        with monkeypatch.context() as unlimited:
            unlimited.setattr(filer, "BODY_MAX", 10**9)
            whole = filer.dbt_body(filer.plan(reds, {reds[0].key: 5}), "dbt-newest", {}, "", "u")
        assert len(whole) <= _GITHUB_BODY_MAX < len(whole.encode("utf-8")), "the premise: over in bytes alone"

        fake, calls = _by_label({"upstream:dbt": [_issue(5, reds[0].key)]})

        def github(argv):
            if argv[:2] == ["issue", "create"]:
                sent = Path(argv[argv.index("--body-file") + 1]).read_bytes()
                if len(sent) > _GITHUB_BODY_MAX:
                    raise SystemExit("gh issue create failed (1):\nbody is too long")
            return fake(argv)

        assert filer.main(["--run", "dbt-newest", "--junit", str(junit), "--run-url", "u"], gh=github) == 0
        text = _created(calls)["upstream:dbt"]
        read_back = filer.open_issue_keys([{"number": 99, "body": text}])
        assert set(read_back) == {r.key for r in reds}, "every key, the tracked one too"
        assert "is open as #5" in text
        assert "<details>" not in text and "The run's log holds the reports." in text
        assert "second line" not in text, "each headline is cut to its first line"

    def test_a_body_under_the_limit_keeps_its_full_reports(self, tmp_path):
        reds = filer.parse_junit(_write(tmp_path, _wide_case(1)))
        text = filer.dbt_body(filer.plan(reds, {}), "dbt-newest", {}, "", "u")
        assert "<details><summary>full report</summary>" in text and "left out" not in text

    def test_edge_a_body_still_over_the_limit_is_refused_and_the_run_ends_red(self, tmp_path, capsys):
        """Edge case, run on the branch and not merged: #302's second box."""

        junit = _write(tmp_path, *(_wide_case(2 * i + 1) for i in range(100)))
        fake, calls = _by_label({})

        def github(argv):
            if argv[:2] == ["issue", "create"]:
                sent = Path(argv[argv.index("--body-file") + 1]).read_bytes()
                if len(sent) > _GITHUB_BODY_MAX:
                    raise SystemExit(f"gh issue create failed (1):\nbody is too long ({len(sent)} bytes)")
            return fake(argv)

        assert filer.main(["--run", "dbt-newest", "--junit", str(junit), "--run-url", "u"], gh=github) == 1
        err = capsys.readouterr().err
        assert "::error::filing under upstream:dbt failed" in err and "body is too long" in err
        print(err)
