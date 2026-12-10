# Verification: how this package proves its claims

- **Status:** living
- **Describes:** `.github/workflows/checks.yml`, `.github/workflows/publish.yml`,
  `.github/workflows/upstream-main.yml`, `.github/workflows/dbt-newest.yml`,
  `.github/workflows/pr-hygiene.yml`,
  `tests/conftest.py`, `tests/test_dex_bridge.py`, `tests/test_upstream_contract.py`,
  `tests/test_conformance.py`, `tests/test_write_tier.py`,
  `tests/test_criterion_guard.py`, `tests/test_documented_commands.py`,
  `tests/test_pin_coherence.py`, `tests/test_ascii_only.py`,
  `tests/test_readme_excerpt.py`, `tests/test_readme_spellings.py`,
  `tests/test_readme_metadata.py`,
  `tests/test_design_docs.py`, `tests/test_package_lists.py`,
  `tests/test_file_upstream_red.py`, `scripts/resolve_engine_range.py`,
  `scripts/file_upstream_red.py`, `scripts/dbt_spelling.py`,
  `scripts/check_readme_excerpt.py`, `scripts/check_readme_spellings.py`,
  `scripts/check_readme_metadata.py`,
  `scripts/drive_dex_against_the_wheel.py`,
  `scripts/drive_the_write_path_against_the_wheel.py`,
  `scripts/run_the_shipped_contract_from_the_wheel.py`,
  `scripts/a_format_outside_the_tree.py`, `src/dagster_dex/planted.py`,
  `examples/walk_the_whole_loop.py`, `examples/run_declared_key_checks.py`
- **Reviewed:** 2026-10-30 at `19a4088`; the sections the shipped planted
  formats touch re-read 2026-11-09 at `bb30439`; the sections the declared-key
  checks example touches re-read 2026-11-10 at `993f479`; the sections the
  tier-3 planted format touches re-read 2026-11-14 at `f5eeb99`; the sections
  the write contract's derived tests touch re-read 2026-11-16 at `4576ea4`; the
  passages it shared with docstrings re-read and cut to citations 2026-11-24
  at `8208278`; the guard table re-read 2026-12-09 at `61b54f8`; the
  sections the daily run against dbt's newest touches written 2026-12-09 on
  #278's branch, read against `main` at `b994a0e`; the sections the parity
  check touches written 2026-12-09 on #283's branch, read against `main`
  at `961fe6d`; the sections the signer check touches written 2026-12-09 on
  #286's branch, read against `main` at `04a7404`; the guard table's rows for
  the package's own lists written 2026-12-09 on #288's branch, read against
  `main` at `5224544`; the jobs, axes and guard tables and the sections that
  name the required checks and the design documents' check written 2026-12-09
  on #293's branch, read against `main` at `eee58e2`

This page describes how the package's claims are checked today: which job
holds which claim, what each check can and cannot see, and where each one has
been shown to fail. It decides nothing. The rules it touches live in
[AGENTS.md](../../AGENTS.md), the method behind them in
[AGENTS.md, *Verification method*](../../AGENTS.md#verification-method), and
every command that runs a check in `AGENTS.md`, from
[*Running the suite*](../../AGENTS.md#running-the-suite) onward. The header
convention is in [README.md](README.md).

## The jobs, and what each one proves

```mermaid
flowchart LR
    PR["pull request"]
    MAIN["push to main"]
    TAG["v* tag"]
    CRON["daily schedule"]
    BYHAND["manual dispatch"]

    subgraph checks["checks.yml"]
        RANGE["engine range: resolve the ends of the published range"]
        ENDS["dex-core floor and ceiling: boundary, upstream contract, the declared-key checks under real Dagster"]
        FLOOR["python 3.10 to 3.13: the suite with no engine (the control)"]
        SUITE["suite: the exact pin, type check, real Dagster, the whole loop"]
        TESTS["tests: refuses unless all four succeeded"]
        HYG["markdown, pull request target, third-party pins, power of ten"]
        HYGPR["closing keywords, pr title"]
    end

    subgraph publish["publish.yml"]
        BUILD["build: signers, control, boundary, wheel, both drivers, the shipped contract"]
        REL["publish: only after the tag gate and a reviewer"]
        REH["rehearse: TestPyPI"]
    end

    subgraph upstream["upstream-main.yml"]
        HEAD["dex-core main: both contract files, red-only"]
        FILE["file_upstream_red.py: one issue per label per new red"]
    end

    subgraph dbtnewest["dbt-newest.yml"]
        NEWEST["dbt newest: the dbt checks against dbt's newest, red-only"]
        DFILE["file_upstream_red.py: one upstream:dbt issue per new red"]
    end

    HPR["pr-hygiene.yml: verification section, one deploy label"]

    PR --> RANGE
    MAIN --> RANGE
    PR --> FLOOR
    MAIN --> FLOOR
    PR --> SUITE
    MAIN --> SUITE
    RANGE --> ENDS --> TESTS
    RANGE --> TESTS
    FLOOR --> TESTS
    SUITE --> TESTS
    PR --> HYG
    MAIN --> HYG
    PR --> HYGPR
    PR --> HPR
    PR --> BUILD
    TAG --> BUILD --> REL
    BYHAND --> BUILD --> REH
    CRON --> HEAD
    BYHAND --> HEAD
    HEAD -->|"on failure"| FILE
    CRON --> NEWEST
    BYHAND --> NEWEST
    NEWEST -->|"on failure"| DFILE
```

Each edge from a trigger is the event that starts the job, and each edge
between jobs is a `needs:`. `publish` runs only on a tag and `rehearse` only
on a dispatch, though both follow `build`.

| Job | Workflow | The claim it holds |
| --- | --- | --- |
| `python 3.x (engine-free)` | `checks.yml` | Everything but `src/dagster_dex/dex.py` runs with dex-core absent, on 3.10 to 3.13 |
| `engine range`, then `dex-core <version>` | `checks.yml` | The boundary and dex-core's own contract pass at both ends of the published `[dex]` range, and real Dagster runs the declared-key checks at each end |
| `suite` | `checks.yml` | The demonstrated pin; the `py.typed` claim, type-checked against the 3.10 floor; the reduction and the scheduled-artifact sketch against real Dagster objects; the whole loop against a real warehouse; the README's quote of that run |
| `tests` | `checks.yml` | Every job above it succeeded, read explicitly |
| `build` | `publish.yml` | Every key in `.github/allowed_signers` is a signing key GitHub lists for the account `.github/CODEOWNERS` names, the distribution builds, dex reads and writes a project through the built wheel, and the contract the wheel ships refuses the formats built to fail it and passes this one |
| `dex-core main` | `upstream-main.yml` | The two contract files still pass against the unreleased head of dex-core; says nothing when they do |
| `dbt newest` | `dbt-newest.yml` | The dbt checks every pull request runs against pinned revisions of dbt's published files still pass against the newest of each; says nothing when they do |
| `pr-hygiene` | `pr-hygiene.yml` | The pull request says how it was verified and carries one `deploy:` label |

The table leaves out the jobs that check the change's text, lint or run a
vendored guard, and the jobs that release rather than check; `_JOBS_LEFT_OUT`
in `tests/test_design_docs.py` names each with its reason, and that file holds
the table to the jobs of the workflows it names, both ways.

The required checks on `main` are `markdown`, `closing keywords`,
`power of ten` and `tests`, read from the branch rules (the command is in
[AGENTS.md, *Change workflow*](../../AGENTS.md#change-workflow)). Everything
else here is advisory: `build` runs on every pull request and blocks nothing,
and `dex-core main` and `dbt newest` never run on one. Why `tests` is an aggregate carrying
that one context, and why its name cannot change, is in
[AGENTS.md, *What CI runs that these three do not*](../../AGENTS.md#what-ci-runs-that-these-three-do-not).

## The engine-absent control

The package's central claim is that `src/dagster_dex/dex.py` is the only module
that imports `exmergo_dex_core`. It is held by running the suite with the engine
not installed: the `python-floor` job in `checks.yml`, on 3.10, 3.11, 3.12 and
3.13, and the first test step of `publish.yml`'s `build`.

- **How it fails.** A module that imports the engine at the top level raises
  `ModuleNotFoundError` when a test imports it, so collection errors and the
  step goes red. `dex.py` itself imports nothing from the engine at module
  level; every engine import sits inside the function that needs it, so the
  control can import `dagster_dex.dex` (as `tests/test_design_docs.py` does)
  without the engine.
- **What it leaves out, and how.** `tests/test_dex_bridge.py` and
  `tests/test_upstream_contract.py` are the files that need the engine. The
  control passes them as `--ignore`, rather than relying on their own
  skip-when-absent, because a skip reads as green.
- **Its red arm.** Measured on 2026-10-30 at `ec96fe4`: `import exmergo_dex_core`
  planted at the top of `src/dagster_dex/model.py` turned the control step into
  five collection errors (`test_artifact.py`, `test_conformance.py`,
  `test_packaging.py`, `test_project.py`, `test_write_tier.py`). There is no
  standing test that plants the import; the failure follows from Python's
  import machinery rather than from anything this repository wrote.

The rule that keeps the control a separate step is in
[AGENTS.md, *The rule that matters most here*](../../AGENTS.md#the-rule-that-matters-most-here).

### Public API only

`TestNoPrivateImports.test_the_boundary_module_imports_nothing_private` in
`tests/test_dex_bridge.py` parses `dex.py` and reads it rather than trusting
it. It hands the source to `engine_imports`, in the same file, which walks the
syntax tree and collects every `exmergo_dex_core` name imported in either
form: the dotted path of a plain `import`, with or without an `as` alias, and
the module path of a `from` import joined to each name it imports. A name with
a dotted segment starting `_` is private, so one rule refuses a private module
and a private name in both forms. The test also asserts that the walk found at
least one engine import, so a walk that matched nothing cannot pass.

What it does not read: an attribute reached after import (a public module
imported, then a private name used off it), and a module imported at run time,
through `importlib` or `__import__`.

The red arm of `engine_imports` is standing. Two tests in the same class feed
planted statements, each inside a method, through that function itself, the
one the real test calls: a private plain import with and without an alias, a
private module path and a private name in a `from` import are each refused,
as is a private name sharing its statement with another name, in either form,
and a public import of either form is found and passes. The real test's own
assertion on `dex.py` has a recorded red arm, not a standing one: measured on
2026-10-30 at `19a4088` against dex-core 1.8.0,
`import exmergo_dex_core._private` and `from exmergo_dex_core._private import x`,
each planted inside a method of `dex.py`, each fail it.

## The axes CI runs

Four axes, three of which install the engine. Each is a different claim, so
none of them can stand in for another.

| Axis | Job | Engine | Interpreter | The claim |
| --- | --- | --- | --- | --- |
| The demonstrated pin | `suite`, and `publish.yml`'s `build` | one exact version, written as a literal | the runner's | The mapping was demonstrated against this version, and every reproduction command names it |
| The published range | `engine-ends` | its floor and its ceiling, resolved | 3.13 | A consumer's resolver at either end gets a combination that ran |
| The interpreter floor | `python-floor` | none | 3.10 to 3.13 | `requires-python` holds for the core |
| The unreleased head | `upstream-main` | dex-core `main`, at a resolved commit | 3.13 | A breaking change upstream is seen at the next scheduled run (daily, best effort), not on bump day |

Why the exact pin and the published range disagree, and must, is in
[AGENTS.md, *The dependency pin, and why there are two of them*](../../AGENTS.md#the-dependency-pin-and-why-there-are-two-of-them).

### The demonstrated pin

`suite` installs dex-core at one exact version and runs the boundary suite, the
upstream contract and the whole loop against it. The version is a literal
string in each step, deliberately: `tests/test_pin_coherence.py` reads literal
pins, and a matrix expression in its place would not be one (see
[Pins held together](#pins-held-together)).

### The ends of the published range

`scripts/resolve_engine_range.py` reads the `[dex]` specifier out of
`pyproject.toml` and asks a resolver (uv, once with the lowest resolution and
once with the highest) what satisfies it. It prints one JSON array on stdout,
which `engine-ends` turns into its matrix. It holds no version literal, the
same argument `tests/test_pin_coherence.py` makes for itself, so the day
upstream publishes a release the promise widens and the matrix moves with it.

- **A resolver, not the index.** The floor is what a consumer's resolver would
  pick, which applies `requires-python` and yanks; computing it by hand would be
  a second implementation of resolution.
- **The specifier is resolved alone.** `--resolution lowest-direct` against
  `.[dex]` drags every direct requirement to its declared floor, and the run
  dies before resolving anything (the script's module docstring).
- **It fails closed.** It exits non-zero rather than printing `[]`, because a
  matrix built from an empty list runs no jobs and reports success. And `tests`
  reads `skipped` as a failure, so an `engine-ends` skipped behind a failed
  `engine range` cannot pass the gate.
- **The cross product is one cell.** The engine axis runs on 3.13, the newest
  interpreter `python-floor` claims. The intermediate interpreters never meet
  the engine here, and 3.10 cannot: dex-core requires 3.11 or later.
- **It installs a warehouse.** The boundary step carries `--with duckdb`, as
  `upstream main` does, for the `maintain verify` reproduction in
  `tests/test_dex_bridge.py` (#179). Those tests skip on an engine older than
  1.12.5, which cannot judge this format, so the demonstrated pin never runs
  them and the ceiling does. From 1.12.5 a missing `duckdb` fails them rather
  than skipping, so a cell without the warehouse goes red.
- **It holds the parser to the reader at the ceiling.**
  `TestTheParserReadsWhatTheReaderReads` in `tests/test_dex_bridge.py` reads
  each of its declaration files through `parse_declarations` and through
  exmergo-dex-core's schema-YAML reader, and compares their keys and joins,
  with each difference a ruling keeps marked on its case (#258). It runs from
  the release its marks were read at, `PARITY_FROM`, so the ceiling cell and
  `upstream main` run it, and the floor cell skips it, as do `suite` and
  `publish.yml`'s `build`, which run the file at the demonstrated pin: within
  the range the reader read several of its cases otherwise (#250, ruling 6.7).
- **It runs the declared-key checks under real Dagster.** A third step runs
  `examples/run_declared_key_checks.py` with the orchestrator, the cell's
  engine and DuckDB. It sits here and not in `suite` because of the engine
  floor: the demonstrated pin predates `maintain verify` judging this format,
  so there no check could be measured. The example reads the installed
  engine's version and asserts that end's whole outcome: at the floor every
  check not measured with the floor's reason, and at the ceiling measured
  passes, measured failures, two keys the engine leaves not measured, and a
  blocking failure failing the run. Its red arm is recorded in
  [*The README's output excerpt*](#the-readmes-output-excerpt), beside the
  other real-Dagster steps.

Red arm: no test plants a resolution failure. On record, the ceiling cell went
red when dex-core 1.11.0 shipped a contract this format had not declined
([#86](https://github.com/catincloud-labs/dagster-dex/pull/86)).

### The interpreter floor

`python-floor` runs the control on 3.10, 3.11, 3.12 and 3.13. The list is
written out, unlike the engine range, because `>=3.10` is open-ended: there is
nothing to resolve, and adding an interpreter is a decision about what is
claimed. The floor is set by the core rather than by the `[dex]` extra, which
cannot install on 3.10; the reason is in
[AGENTS.md, *The Python floor*](../../AGENTS.md#the-python-floor).

### The unreleased head: red-only, and it files

`.github/workflows/upstream-main.yml` runs daily and on dispatch, never on a
pull request.

1. It resolves the upstream branch or tag to a commit first, and installs the
   engine from that commit, so the commit an issue names is the commit that was
   tested. An empty answer fails the run.
2. It runs `tests/test_upstream_contract.py` and `tests/test_dex_bridge.py`
   against that engine, with `DEX_UPSTREAM_CONTRACT_REQUIRED=1`, writing junit.
3. It uploads the tested commit as an artifact, green or red.
4. On failure only, `scripts/file_upstream_red.py` reads the junit and opens
   one issue labelled `upstream:dex` and `area:ci`, its body opening with
   `Feeds: none (chore)`, quoting the failing assertion and where
   upstream stands against the last green run on `main`: the commit range
   since then, that upstream did not move, or that no green run is on record
   to name a range from. A red that is a failure to fetch dbt's pinned
   schemas, which `tests/test_dex_bridge.py` validates each edit against, is
   not exmergo/dex's: it opens an issue labelled `upstream:dbt` instead, as
   [dbt's newest](#dbts-newest-red-only-and-it-files) says (#256's ruling).

Green is reported nowhere. The filer runs on `if: failure()`, so the job stays
red; `continue-on-error` would turn it green.

- **The de-duplication key.** One open issue per key, read back from marker
  lines in the body of each open issue carrying the red's label, so a red is
  never absorbed into an issue of the other label. A key is the test id, except for the
  coverage guard in `tests/test_upstream_contract.py`, which is one id that goes
  red for every new upstream contract: its key adds the contract names its
  assertion lists, so a second new contract is not absorbed into the first one's
  issue. A closed issue stops counting.
- **Fail closed.** A red with no junit file, or a junit with nothing red in it,
  is the install or collection breaking before pytest judged anything. It is
  filed under its own key.
- **Its red arms.** `tests/test_file_upstream_red.py` covers the keying, the
  de-duplication, the fail-closed arm, the title rule and the three arms of the
  range line, with `gh` handed in as a callable. In the workflow itself two
  forced reds are on record, both real machinery on a real tree and both
  reproducible by dispatch: `package_dir` set to `packages/dex-core-stub` is
  refused by uv on a metadata-name mismatch before pytest runs (the
  install-failure arm, filed under its own key), and `upstream_ref` set to
  `v1.4.0` fails collection because the conformance module did not exist yet
  (the test-keyed arm). A dispatch is refused until the workflow file exists on
  the default branch, measured as an HTTP 404. A third, for the schema-fetch
  arm, is owed after #257's pull request merges: `dbt_schemas_ref` set to
  `b5a5d67a6530f1b7cd3cb591c23c1ae381367e4f`, a commit of dbt-jsonschema
  older than its `latest` schema, reads dbt there, and that file's fetch is a
  404 filed under `upstream:dbt`. Measured on a desk, not by a run.

Why it is a separate workflow file, and why `tests/test_pin_coherence.py`
correctly does not see its git URL, is the preamble of `upstream-main.yml`.

### dbt's newest: red-only, and it files

`tests/test_dbt_spelling.py`, `tests/test_dbt_spelling_writes.py` and the
write-side check in `tests/test_dex_bridge.py` run on every pull request
against pinned revisions of dbt's published files, each checked against the
sha256 beside its pin in `registries/dbt-spelling.yml`. So they guard this
package's own changes and cannot see dbt move. `.github/workflows/dbt-newest.yml`
runs the same three files daily and on dispatch, never on a pull request,
against the newest of each input (#257; #250, rulings 7.1, 7.2 and 8.2).

1. It resolves each pin's newest revision first, as the pin's `newest` field
   says: `head`, `dbt-labs/dbt-jsonschema`'s default branch head, read once
   for both schemas; `release`, dbt-utils' latest release on GitHub or
   dbt-adapters' latest on PyPI. `scripts/dbt_spelling.py` writes them to a
   file, and anything it cannot resolve fails the run before a check.
2. It runs the three files at the tested engine pin, with
   `DBT_SPELLING_NEWEST` naming that file, so every check reads the revisions
   resolved, unchecked: the newest moves, and has no sha256 to be checked
   against. The engine is the pin, so a red here is dbt's, never the engine's.
3. It uploads the revisions as an artifact, green or red.
4. On failure only, `scripts/file_upstream_red.py --run dbt-newest` opens one
   issue labelled `upstream:dbt` and `area:ci`, naming each revision read
   beside its pin. Each red is a case the owner rules on that issue (#250,
   decision 3), and a pin moves only in the change that applies the ruling
   (#250, ruling 8.3).

Green is reported nowhere, and the filer runs on `if: failure()`, as above.

- **How a failure to read dbt's files is told from a check's red.** Three
  keys, each read off the junit. A run that resolved nothing, or reached no
  test, is the fail-closed key above. A file that cannot be fetched, or
  arrives and cannot be read as its pin says (a wheel without its member, a
  schema that is not JSON), raises `FetchFailed`, naming its pin and the
  revision, after its retries (a file whose sha256 is not its pin's raises
  `PinMismatch`, in the pinned runs); every test either stops is one red,
  keyed `fetch::<pin>@<revision>` (or `mismatch::`), and from the `upstream
  main` run it files here too. A fetch that failed is raised again, not tried
  again, in the same process, so a host that hangs costs one pin's retries
  (about three minutes) per test file that loads the fetcher, within either
  job's time limit, where a cancelled job would file nothing. A check that disagrees with dbt writes one `dbt finding:` line per
  finding, and each finding is a key of its own, so a second disagreement
  arriving while the first one's issue is open is filed rather than absorbed.
- **De-duplicated within its label.** Only open `upstream:dbt` issues are
  read back, so a red here and one from `upstream main` never absorb each
  other.
- **Its red arms.** `tests/test_file_upstream_red.py` covers the routing, the
  three keys and the title rule; `tests/test_dbt_spelling.py` covers
  `FetchFailed`, the read at the resolved revisions and the resolver, with the
  network handed in as fakes, and holds the workflows that read unchecked to
  the two that should. Three forced reds, one per arm, are reproducible by
  dispatch and measured on a desk before the workflow merged (#257's pull
  request): `dbt_utils_ref` set to `0.0.0` (fail-closed),
  `jsonschema_ref` set to `da8efc341f3f88af46f0fe1a4f446a746c478733` (a
  fetch failure: older than `latest_fusion`), and `jsonschema_ref` set to
  `a9ba3c2e1485895e7240200485d8443040c8dd41` (the checks' findings). The
  dispatches themselves are owed after that merge.

Why it is a file of its own is the preamble of `dbt-newest.yml`.

### When upstream's contract is missing, skipped or grown

Three guards keep the upstream contract step from reading green over
assertions that never ran.

- **Missing.** `DEX_UPSTREAM_CONTRACT_REQUIRED=1` turns a failed import of
  dex-core's conformance module from a skip into a collection error. Every CI
  step that runs `tests/test_upstream_contract.py` sets it. On record: the
  `v1.4.0` forced red above is this arm firing.
- **Skipped.** `tests/conftest.py` fails the run when a test marked
  `criterion` (an assertion dex-core's suite makes about this format) is
  skipped while that variable is set, and when a marked file collects nothing.
  `tests/test_criterion_guard.py` drives the real `conftest.py` in a
  subprocess and asserts four arms: loud, quiet, empty, and that the contract
  file still carries the marker.
- **Grown.**
  `test_every_contract_upstream_ships_is_mixed_in_or_explicitly_declined`
  enumerates every contract class dex-core ships and fails on one this
  repository neither mixes in nor declines by name. On record it fired for
  1.9.0 ([#64](https://github.com/catincloud-labs/dagster-dex/pull/64)) and
  1.11.0 ([#86](https://github.com/catincloud-labs/dagster-dex/pull/86)).

What none of them sees, stated in `tests/conftest.py`: upstream deleting an
assertion from inside a contract this format mixes in.

## What the shipped contracts catch, and what the drivers add

Two conformance suites judge this format. `tests/test_conformance.py` runs this
package's own contract, `dagster_dex.conformance`, which checks that the
neutral model says what was meant, and holds the formats `dagster_dex.planted`
ships to the tests each is built to fail. `tests/test_upstream_contract.py` runs
dex-core's, which checks that dex-core can safely read and write through it.
A format can satisfy either alone.

### The measurement, and what it was measured against

The record, from pull request
[#25](https://github.com/catincloud-labs/dagster-dex/pull/25) on 2026-08-18,
at package 0.2.0 against dex-core 1.6.6: five defects planted one at a time in
`propose_edits`, and dex-core's `EditableProjectContract` and
`PlacingProjectContract` caught two. Three were named as passing both in full:
an all-or-nothing that writes the clean targets beside a conflict, a create
pinned to absence that is not checked, and containment by string prefix rather
than by path segment. The two that were caught are not named in the record.

Re-read on 2026-10-30. The three named defects were rebuilt from those
descriptions, each as one replacement in `src/dagster_dex/project.py`:

- **writes the clean targets beside a conflict:** in `propose_edits`, the
  early `return EditOutcome(conflicts=tuple(conflicts))` under
  `if conflicts and not confirmed:` is replaced by dropping the conflicting
  targets from `planned`, so the rest are written;
- **a create pinned to absence is not checked:**
  `if found != edit.pinned_hash:` becomes
  `if edit.pinned_hash is not None and found != edit.pinned_hash:`;
- **containment by string prefix:** the `any(...)` that `_within` returns
  becomes `any(str(candidate).startswith(prefix) for prefix in surface)`.

They were calibrated first: at `1c3dfab`, the commit that recorded the
measurement, against dex-core 1.6.6, each passes both contracts in full, as
the record says, and fails one test in this package's own suite. Then at
`ec96fe4` against dex-core 1.8.0. The column for this package's own shipped
contract, `dagster_dex.conformance.EditableProjectContract`, was measured
later and with no engine installed: on 2026-11-14 at `f5eeb99` each defect
passed all five of its tests
([#191](https://github.com/catincloud-labs/dagster-dex/issues/191), comment
6885835798), and on 2026-11-16 at `4576ea4`, with the three tests
[#200](https://github.com/catincloud-labs/dagster-dex/issues/200) derives
from the contract's one hook, each fails the one built for it and passes the
other seven (#200, comment 6933204593):

| Planted in `propose_edits` | Contracts at 1.6.6 | Contracts at 1.8.0 | This package's contract | This package's suite |
| --- | --- | --- | --- | --- |
| Writes the clean targets beside a conflict | pass | fail: `test_a_refused_apply_leaves_every_target_alone` | fail: `test_one_conflict_refuses_the_clean_edit_beside_it` | fail: `test_one_conflict_refuses_the_whole_set` |
| A create pinned to absence is not checked | pass | fail: `test_a_create_pinned_absent_refuses_a_target_that_now_exists` | fail: `test_a_create_whose_target_now_exists_is_a_conflict` | fail: `test_a_create_whose_file_now_exists_is_a_conflict` |
| Containment by string prefix | pass | fail: `test_write_edits_refuses_a_path_outside_the_declared_surface` | fail: `test_a_key_that_only_shares_a_prefix_with_the_surface_is_refused` | fail: `test_a_prefix_does_not_admit_a_sibling_that_merely_starts_with_it` |

Each 1.8.0 failure is in both write-tier classes, the live-graph one and the
artifact one. The three assertions arrived in dex-core 1.7.0: listing the test
methods of the two contracts shows none of them at 1.6.6 and all three at
1.7.0. The floor of the published `[dex]` range is above 1.7.0, so every
engine this package admits carries them. The 1.6.6 figure is history: it is
true of the engine it was measured on, and of none this package installs.

The write-path driver's own four recorded mutations, in
`src/dagster_dex/dex.py`, were re-run the same way at `ec96fe4` against 1.8.0.
As replacements: in `edit_path`, `if kind is not EditKind.SCHEMA_YML:` becomes
`if kind is not None:`; `editing_surface` returns `[]`; `def load(self)` is
renamed `def _not_load(self)`; and in `write_edits`,
`written=list(outcome.written)` becomes
`written=[edit.key for edit in proposed]`.

| Planted in `dex.py` | Contracts at 1.8.0 | The write-path driver |
| --- | --- | --- |
| Placement declines `SCHEMA_YML` | fail: `test_it_places_at_least_one_kind` | fails leg 2 |
| The editing surface is declared empty | fail: `test_every_placement_lands_inside_the_declared_surface` | raises an uncaught `PlanError` from dex during leg 3, rather than naming the leg |
| `load()` is not implemented | fail: 21 tests, among them `test_satisfies_the_placing_protocol` | fails leg 1 |
| `write_edits` reports a write it did not do | fail: `test_the_write_result_reports_what_happened`, among six | fails leg 6 |

All seven were run once more against dex-core 1.16.6, the ceiling of the
published range as `scripts/resolve_engine_range.py` resolved it that day, and
each fails the shipped write contracts there too; the unmutated tree passes
them. So, measured on 2026-10-30 at 1.8.0 and at 1.16.6, the seven write-path
defects on record (the three #25 named as passing, and the driver's four) each
fail the shipped write contracts, and each also fails this package's own suite.
That is a reading of seven defects at two engines, not a proof: the contracts
are behavioural rather than exhaustive, and say so. The first three also fail
this package's own contract since #200, as the table shows. The driver's four
are in `dex.py`, which this package's contract does not run, so they were not
measured against it.

**Not every planted defect on record is a write-path one, and the contracts
do not catch the others.** The notes mutation
([Notes asserted on the layer](#notes-asserted-on-the-layer)) passes the
shipped contracts at both engines, and passes the read-path driver too; only
this package's own test sees it. The two defects #25 recorded as caught were
never named, so they were not re-planted.

### What the drivers add

The contracts call the format's methods from a test, against the working
tree. The two drivers take the route a host takes, and that route is their
claim:

- they run against the **built wheel**, installed by path in `publish.yml`'s
  `build`, after the step that proves the wheel imports, declares its entry
  point and ships `py.typed`;
- they build the project through dex-core's own entry-point scan
  (`resolve_project_factory`) and `construct_project`, rather than by
  importing a project class (they import `dagster_dex` only for fixtures and
  the version line);
- the write-path driver runs dex's own `maintain reconcile`, `transform plan`
  and `transform apply`, and reads the result back through `definitions()`.

No defect is on record that the shipped contracts miss and a driver catches.
The one the contracts miss above, the read-path driver misses too; the
write-path driver was not run against it.
What the drivers would catch that the contracts cannot is a defect on that
route: a wheel missing a module, a broken entry point, a plan that dex refuses.

**`scripts/drive_dex_against_the_wheel.py`**, the read path, in four legs: an
artifact written from the wheel, the factory resolved through the entry point,
the project built from an `artifact:` option, and the content of all three
layers asserted. The content leg is what separates it from a smoke test: a
format that resolved, built and returned empty layers passes the first three,
and an empty transform layer reads as no drift. Red arm: none on record.

**`scripts/drive_the_write_path_against_the_wheel.py`**, the write path, in
fifteen legs. Legs 1 to 6 take the live-graph route: tier 3 from a
`declarations:` directory, reconcile producing a plan edit rather than an
advisory, plan, apply, the key read back as declared, and a human edit behind
a second plan that the apply must refuse. Legs 7 to 15 take the artifact
transport, which is a different construction route with two keyspaces meeting.
Leg 13 is the leg that decided the design: a reconcile proposal read back as a
declared key over the artifact transport, with no artifact regenerated. The
module docstring gives each leg's reason.

- **It bails after leg 1 when the tier is not reached.** Every later leg calls
  a method the write tier adds, so pressing on against a tier-2 project would
  report an `AttributeError` traceback instead of naming the leg. Found by
  running it against the tree from before the write tier existed.
- **The run stops at the first failed leg.** Once a check has failed,
  `announce` returns `False` and `main` returns the report, so no later leg
  runs. A leg that raises, as dex's `PlanError` does above, ends the run with
  a traceback instead of a named leg. So a mutation can only be shown to fire
  the earliest leg it breaks. A mutation that breaks both transports fires on legs 1 to 6 and never
  reaches the artifact half, so it says nothing about that half. Measured
  rather than reasoned, like the next point.
- **Leg 11's pin assertion is a backstop no mutation reaches.** It was written
  for a view over the keys the artifact itself holds; leg 10 catches that
  first, because reconcile merges into the text the view hands it and an empty
  view yields no edit. Two other candidate mutations fired legs 12 and 4. The
  leg says so.
- **Its red arms.** Recorded in #25: the script run against the tree from
  before the write tier existed (`abd2df5`) failed leg 1, and the four `dex.py`
  mutations above each exited non-zero. Re-run on 2026-10-30, with the legs
  shown in the table.

The rule that neither driver is dropped, and the command that runs the
write-path one, are in
[AGENTS.md, *The two drivers*](../../AGENTS.md#the-two-drivers-and-why-passing-the-contracts-is-not-enough).

### This package's contract, from the wheel

`tests/test_conformance.py` runs `dagster_dex.conformance` from the working
tree. An implementer runs it from an install, with a test module of their own,
so `build` does that too, after both drivers and with no engine installed.
`scripts/run_the_shipped_contract_from_the_wheel.py` copies
`scripts/a_format_outside_the_tree.py` into an empty directory, runs pytest
there, and reads each test's outcome out of a JUnit report. A probe started
with the same `python -I` from the same directory first checks that the
package, the contract and `dagster_dex.planted` import from the install
rather than the tree, names the distribution file installed, and reads the
test names each installed contract defines; every class has to run exactly
those.

- **The refusing arm is read first.** Each format `dagster_dex.planted` ships
  has to fail exactly the tests it is built to fail, with the error it is built
  to raise, and pass every other test of its tier's contract: the tier-2
  classes run the tier-2 contract's tests, and the tier-3 classes the
  tier-3 contract's. `SourceBlindProject`, `RaisingProject`,
  `DataTestsBlindProject` and `ArgumentsBlindProject` are tier 2. The
  rest are tier 3. Which tests each fails is in its class docstring:
  four for `ConfirmBlindProject`, and one each for the three write-path
  defects on record
  ([*The measurement, and what it was measured against*](#the-measurement-and-what-it-was-measured-against)),
  `HalfRefusingProject`, `CreateBlindProject` and `PrefixMatchingProject`.
  Only then is the passing arm read: `DagsterProject` through the
  tier-2 contract and `EditableDagsterProject` through the tier-3 one, every
  test green.
- **What it does not reach.** The tier-3 contract stages one scenario through
  its hook and derives three more from it
  ([#200](https://github.com/catincloud-labs/dagster-dex/issues/200)), one per
  write-path defect on record. So it reaches what those four scenarios
  exercise, under the assumptions the `EditableProjectContract` docstring
  states. It does not run `dex.py`, so the write-path driver's four `dex.py`
  defects are outside it, and like dex-core's it tests behaviour and is not
  exhaustive.
- **Its red arms.** Measured on 2026-11-09, each against a wheel built from a
  mutated copy of the tree unless named otherwise:
  - correcting `SourceBlindProject`'s fingerprint turned the refusing arm red
    on its two tests, with `RaisingProject` still red as built, and
    correcting `RaisingProject`'s parse did the same the other way round;
  - a wheel without `planted.py`, and one without `conformance.py`, were red
    at the import check, before pytest ran;
  - a test module whose `TestRaisingProject` drops one contract test was red
    on shape, naming the test;
  - the runner under an editable install of the tree, instead of the wheel,
    was red on isolation, naming the three modules.

  The corrected `SourceBlindProject` also turned
  `tests/test_conformance.py::test_each_planted_defect_fails_exactly_the_tests_it_is_built_to_fail`
  red for `SourceBlindProject` alone.

  Measured on 2026-11-14 the same way: correcting `ConfirmBlindProject`, so
  that it passes `confirmed` through, turned the refusing arm red on its two
  tests, with the two tier-2 formats still red as built, and turned
  `tests/test_conformance.py::test_each_planted_write_defect_fails_exactly_the_tests_it_is_built_to_fail`
  red for it.

  Measured on 2026-11-16 the same way, once for each of the three formats
  #200 added: correcting it, so that its `propose_edits` is the one it wraps,
  turned the refusing arm red on its one test, reported as expected to fail
  and passing, and turned
  `tests/test_conformance.py::test_each_planted_write_defect_fails_exactly_the_tests_it_is_built_to_fail`
  red for it alone.

## Claims in prose, held to runs

A document that quotes output, names a command or names a version is making a
claim. These guards hold such claims to something that runs.

### The README's output excerpt

`suite` runs `examples/walk_the_whole_loop.py`, a real Dagster graph against a
local DuckDB warehouse, and keeps its stdout. `scripts/check_readme_excerpt.py`
then refuses any line in the README's marked excerpt that the run did not print
as a whole line. Whole lines, because a substring would pass a quote left
behind when the printed line grew; exactly one marked block, because a guard
that found none would check nothing and pass. `set -o pipefail` keeps the
`tee` from reporting the example's own failure as success.

It holds the quoted lines only, not the prose beside them.
`tests/test_readme_excerpt.py` runs in the control and is the red arm: a line
the run did not print, a longer printed line, and a README with no marker, two
markers, an unclosed fence, an empty block or a line quoted twice are each
refused.

The example has its own load-bearing assertion: a broken grain on `dim_date`
reports `fact_sales` among the impacted models, which only the asset graph
connects. It is recorded in `checks.yml` as failing when the `deps=` edge is
removed.

Two other `suite` steps and one `engine-ends` step run real Dagster objects,
and nothing else does: every test uses fakes, so the suite runs without an
orchestrator. `examples/reduce_asset_graph.py` is what would notice
`from_asset_graph` breaking against what Dagster actually hands it, and
`examples/write_project_artifact.py` executes the README's scheduled-artifact
sketch. Red arm: none on record for either.

`examples/run_declared_key_checks.py` is the `engine-ends` step: a job over
`AssetSelection.checks` runs the declared-key checks in process against a
DuckDB warehouse, and the example asserts each check's measured, passed and
severity, the run's success, and that no asset materialized. Its red arm is
recorded, measured on 2026-11-10 at `993f479` with the engine at 1.8.0 and at
1.17.5, one planted executor defect at a time, each run once unplanted first
as the positive control:

- an unmeasured verdict reporting passed: red at both ends;
- an unmeasured blocking claim reported as ERROR: red at both, and at 1.8.0
  Dagster names all five checks as the run's blocking failures;
- an executor that never calls the engine and passes every key: red at both;
- the join note not logged: red at both;
- a blocking claim's failure kept at WARN: red at 1.17.5, and green at 1.8.0,
  where no key is measured, so there is no failure for it to block.

### Documented commands

`tests/test_documented_commands.py` parses every shell-labelled fence in every
tracked markdown file and reads each line that starts a command (`uv run`,
`DEX_UPSTREAM_CONTRACT_REQUIRED`, `python scripts/`, `npx`), with line
continuations joined. It does not run them; running them would be the
pipeline a second time, and the defects it was written for live in the parse.
For each command it refuses an elision marker such as `"..."`, a literal
backslash-n where a continuation was meant, a named `.py` path that does not
exist, and a `uv run` without `--no-project`.

The defect it was written for: a command ending `python -c "..."`. `...` is a
bare `Ellipsis`, so the command ran, exited 0 and checked nothing, and a
reader saw the exit code CI produces.

- **Its floor.** At least six commands found, from at least `AGENTS.md` and
  `README.md`, so a pattern that stopped matching cannot leave every
  other assertion vacuously true.
- **Its scope list fails open**, so it is checked per fence: a command in a
  fence with a label outside the shell list is refused. Recorded in its
  docstring as measured by relabelling one fence.
- **Red arms.** The floor and the per-fence check are positive controls on the
  corpus. The elision, newline, path and `--no-project` checks have no planted
  red in the tree.

### Pins held together

`tests/test_pin_coherence.py` scans every tracked file for an
`exmergo-dex-core` pin and asserts a relation rather than equality: every exact
pin names one version, and every compatible-release pin shares that version's
minor without floating ahead of it. Aligning the two fails, and so does letting
them drift. Its `EXPECTED` map counts sites per file and per operator, so a
deleted pin cannot be masked by one added elsewhere and an operator moved in
place is seen. It holds no version literal, so a bump never edits it.

What it does not see, by design: the matrix expression in `engine-ends` and
the git URL in `upstream-main.yml`. Neither is a pin, which is why a grep for
version literals sees only the demonstrated-pin axis.

Red arm: none standing in the tree. Its comments record two: an earlier version
that counted sites without operators passed a mutation aligning
`pyproject.toml` to `==`, and new pin sites turned it red on the first run
after they were added.

### ASCII

`tests/test_ascii_only.py` checks every file `git ls-files` reports, the
package metadata and the runtime messages, so it holds for files nobody has
written yet. Its red arms are standing: `test_the_check_can_actually_fail`,
`test_the_file_check_reports_every_arm` with planted bytes at known offsets,
and the unreadable-file and quoted-name cases. Why the repository is ASCII is
in [AGENTS.md, *This repository is ASCII*](../../AGENTS.md#this-repository-is-ascii).

### The design documents

`tests/test_design_docs.py` holds every document in this directory to its
header, its Describes paths, the `dagster_dex` names it uses and its relative
links, the repository's `README.md` to its links into the tree, and the
tables that list a set the code holds to that set;
[README.md, *What is checked*](README.md#what-is-checked) lists exactly
what. Its standing red arms cover the readers it relies on:
`test_the_symbol_check_reads_a_known_name_both_ways`,
`test_the_link_reader_refuses_what_it_cannot_read`,
`test_an_absolute_link_into_the_tree_that_lands_nowhere_is_refused` and the
heading slug. The table comparisons' red arms are recorded on the pull request
that added them, one planted defect at a time. The
header and Describes-path checks have no planted red. None of it can tell
whether the prose is true.

### Notes asserted on the layer

Each translated layer carries its own disclosure notes, and the tests in
`tests/test_dex_bridge.py` assert on the layer rather than on the function that
feeds it, because the function can be right while the value never arrives (the
rule and the defect behind it are in
[AGENTS.md, *Sharp edges*](../../AGENTS.md#sharp-edges)). Verified by mutation
rather than by reading: removing `notes=` from `to_semantic_layer` in `dex.py`
turns `test_an_unresolvable_field_arrives_as_none_and_is_disclosed` red on
*"the pairing is the layer's job now, not the caller's"*. Re-run on 2026-10-30
at `ec96fe4`, against dex-core 1.8.0: that test, alone, fails.

## Where each guard's red arm lives

The method is to show a guard failing on a planted defect before reading its
green ([AGENTS.md, *Verification method*](../../AGENTS.md#verification-method)).
Standing means a test that plants the defect on every run; recorded means a
mutation measured once and written down where the *Red arm* cell says; none
means none is on record. The table covers what runs before a merge. The release path in
`publish.yml` (the tag-signature step, the version-match gate, the provenance
read-back, and the wheel-content step that `build` also runs) is left out,
and its red arms are not read here. The signer check in `build` is not left
out: it needs no tag and runs on every pull request.

| Guard | Red arm | Kind |
| --- | --- | --- |
| Engine-absent control | A planted engine import, five collection errors (2026-10-30), recorded on this page | recorded |
| `dex.py` imports public API only | Planted private imports of both forms, through the function the test calls; both forms planted in `dex.py` (2026-10-30), recorded on this page | standing and recorded |
| `scripts/resolve_engine_range.py` | Fails closed by exit code; no test | none |
| `engine-ends` | The 1.11.0 ceiling red, recorded on #86 | recorded |
| `tests` aggregate | Reads every result; no test | none |
| `DEX_UPSTREAM_CONTRACT_REQUIRED` | The `v1.4.0` forced red, recorded in `upstream-main.yml` | recorded |
| Criterion guard, `tests/conftest.py` | Four arms in `tests/test_criterion_guard.py` | standing |
| Upstream contract coverage guard | Fired for 1.9.0 and 1.11.0, recorded on #64 and #86 | recorded |
| `scripts/file_upstream_red.py` | `tests/test_file_upstream_red.py`; two forced reds, recorded on this page | standing and recorded |
| `dbt newest`, and the schema-fetch arm of `upstream main` | The resolver and `FetchFailed` in `tests/test_dbt_spelling.py`; four forced reds measured on a desk (2026-12-09), recorded on #257, their dispatches owed | standing and recorded |
| Parity with exmergo-dex-core's reader, in `tests/test_dex_bridge.py` | Each kept difference aligned in turn, each parser branch the cases read deleted, and the marks ignored, against 1.19.4 (2026-12-09), recorded on #283 | recorded |
| dex-core's write contracts | The seven mutations above, at both ends of the range, recorded on this page | recorded |
| Read-path driver | None found | none |
| Write-path driver | Pre-write-tier tree and four mutations, recorded on #25 and re-run on this page | recorded |
| `dagster_dex.conformance`, in `tests/test_conformance.py` | The formats `dagster_dex.planted` ships, each held to the tests it fails; a corrected defect (2026-11-09, 2026-11-14, 2026-11-16), recorded on this page | standing and recorded |
| The planted-format lists, in `tests/test_conformance.py` | A format on no list, a `Test*` class on no list, `REFUSING` out of step, a table row missing or extra (2026-12-08), recorded on #272 | recorded |
| The package's own lists, in `tests/test_package_lists.py` | A public name left out of each module's `__all__`, an imported name or another module's private name listed, a `dagster_dex/` constant left out of `_METADATA_KEYS` and a stray entry in it, each listed option no longer read by `project_from_context`, and an option listed with no case (2026-12-09), recorded on #288 | recorded |
| `--strict-markers`, in `pyproject.toml` | An unregistered marker on a test: red with the setting, green without it (2026-12-09), recorded on #288 | recorded |
| The shipped contract from the wheel | The same formats, read per test; each defect corrected, a wheel missing either module, a dropped test, an editable install (2026-11-09, 2026-11-14, 2026-11-16), recorded on this page | standing and recorded |
| `scripts/check_readme_excerpt.py` | `tests/test_readme_excerpt.py` | standing |
| `scripts/check_readme_spellings.py` | `tests/test_readme_spellings.py` | standing |
| `scripts/check_readme_metadata.py` | `tests/test_readme_metadata.py` | standing |
| The whole loop's impact assertion | The `deps=` edge removed, recorded in `checks.yml` | recorded |
| The other two real-Dagster example steps | None found | none |
| The declared-key checks example | Five planted executor defects, at both ends of the range (2026-11-10), recorded on this page | recorded |
| `tests/test_documented_commands.py` | The fence relabelling, recorded in its docstrings; the floor and the per-fence check are positive controls on the corpus, which plant nothing | recorded |
| `tests/test_pin_coherence.py` | The operator alignment; new sites caught on first run; both recorded in its comments | recorded |
| `tests/test_ascii_only.py` | Planted bytes | standing |
| `tests/test_design_docs.py` | The resolver, link reader and slug; a planted defect per table comparison, the *Kind* and *Tier* cells and the status vocabulary, recorded on #293 (2026-12-09); none for the header and Describes-path checks | standing and recorded |
| Notes on the layer | `notes=` removed, recorded on this page (re-run 2026-10-30) | recorded |
| Type check (`mypy`) | None found | none |
| Signer check, in `publish.yml`'s `build` | A key the account does not list, an endpoint the API answers 404 to, and a listed key hidden inside quoted fields, each on its own `build` run (2026-12-09), recorded on #286 | recorded |
| Vendored guards: closing keywords, pr title, pull request target, third-party pins, power of ten, verification section, deploy label | Each job runs the checker's self-test before the checker | standing |

The vendored guards are copies of checkers kept elsewhere and compared from
there, so their self-tests are the only red arm this repository runs. Which
files are vendored, and the rule for them, are in
[AGENTS.md, *Change workflow*](../../AGENTS.md#change-workflow) and in the
comment on each job that runs one.
