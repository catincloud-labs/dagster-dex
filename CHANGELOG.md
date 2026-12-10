# Changelog

What changed between releases, and what it costs a consumer to move.

This file starts at `0.3.0` and describes the two releases before it from the
git history rather than from notes nobody wrote at the time. `0.1.0` and `0.2.0`
shipped without one, which is why their entries are shorter than they deserve:
what is here was recovered, and a recovered entry cannot say what the author was
thinking.

**The seam follows semantic versioning from 1.0.0.** Entries name breaking
changes explicitly, because that is the reason a consumer opens this file.
Before 1.0.0 a minor could carry one; from 1.0.0 one waits for 2.0. Pin the
major if you depend on the contract.

## 1.5.0 - 2026-12-10

`dagster_dex.dex` lists `GRAIN_COVERAGE_FROM` in its `__all__`, and the
suite compares the package's own lists with what they list (#262, under the
registries epic's decision 5, #249). The `[dex]` extra's engine floor and the
tested pin move to exmergo-dex-core 1.10.0, the first release in which 1.4.0's
`data_tests=True` works end to end (#271). The parser reads a join to a
model in another package or project, which it noted and read as no join
(#294).

**What it costs to move.** A pin on the major, `dagster-dex~=1.0`, admits
1.5.0. **The `[dex]` extra is `~=1.10`, from
`~=1.8`:** a consumer held on exmergo-dex-core 1.8.x or 1.9.x stays on
dagster-dex 1.4.x, which was tested against those engines at its release,
and one on 1.10.0 or later loses nothing. A consumer without the `[dex]` extra sees no difference
from the floor. **The parser's note for a package `ref()`, which 1.4.0
added, is withdrawn,** and a file declaring one gives one more join, with
or without the extra (*Fixed*). Nothing else 1.4.0 offered is withdrawn.
Under SECURITY.md's rule that only the latest minor receives fixes, 1.4
receives none from this release on, including for a consumer held there by
the engine floor. **`from
dagster_dex.dex import *` now also brings in `GRAIN_COVERAGE_FROM`,** the
first exmergo-dex-core release whose `maintain verify` result carries
`grain_coverage`, as a version tuple. A module that star-imports
`dagster_dex.dex` after binding a name `GRAIN_COVERAGE_FROM` of its own has
that name replaced. A consumer that imports it by name sees no difference:
it has been importable by name since 1.2.0. **Code that relies on the star
import bringing it in pins `dagster-dex~=1.5`,** since
`~=1.0` and `~=1.4` also admit 1.4.0, which does not list it.

**Why this is a minor and not 2.0.** One name is added to one `__all__`, and
none is removed. Making `GRAIN_COVERAGE_FROM` private instead would have
removed a name importable since 1.2.0, a breaking change, which waits for 2.0
(#249's pin, item 7). No signature under `src/` changes, and the rest of
the change to `src/dagster_dex/dex.py` is comments and docstrings, and a
note that reads the metadata key it names from `dagster_dex.project`, its
text unchanged (#299). One behaviour changes,
a fix to what the parser reads, under *Fixed* below. The engine
floor moves in this minor by the owner's ruling on #271 (comment
7567431195), as 0.5.0's and 0.6.0's did in theirs: it moves no name and no
signature of the seam, and the release that raises it is a minor, not a
patch.

### Added

- **`GRAIN_COVERAGE_FROM` is listed in `dagster_dex.dex.__all__`**
  (`src/dagster_dex/dex.py`, #262). `VERIFY_JUDGES_FROM`, the floor beside
  it, was already listed, and `docs/design/dagster-to-dex.md` already named
  it as `dagster_dex.dex.GRAIN_COVERAGE_FROM`.
- **The suite compares the package's own lists with their sources**
  (`tests/test_package_lists.py`, #262, under #249's ruling 5.2), in the
  step that runs without the engine: each module's `__all__` with the public
  names the module defines, both ways; `_METADATA_KEYS` in `checks.py` with
  the constants there whose values begin `dagster_dex/`, both ways; and one
  case per option `project_from_context` accepts, red when it stops reading
  that option. Nothing here ships in the wheel.
- **The README links what each engine release changed for this package**
  (`registries/engine-releases.yml`, #260, under #249's rulings 2.5, 3.3
  and 7.8): one entry per exmergo-dex-core behaviour the package depends
  on, with the release that introduced it, linked beside the engine range
  under *Running it*. `tests/test_engine_releases.py` checks the file's
  shape and holds it equal to every `*_FROM` constant and to the
  contracts the upstream contract test declines under a condition, both
  ways, in the step that runs without the engine. The file ships in
  neither the wheel nor the sdist, and the changelog's entries stay as
  written.

### Changed

- **The `[dex]` extra is `~=1.10`, from `~=1.8`**
  (`pyproject.toml`, #271). 1.4.0's conformance builders list a key's tests
  under `data_tests:` on request (`data_tests=True`), and below
  exmergo-dex-core 1.10.0 `maintain reconcile` misses a test listed there,
  so that option worked end to end only from 1.10.0. The tested pin is
  1.10.0, at every site `tests/test_pin_coherence.py` counts.
- **The whole-loop example writes `data_tests:`**
  (`examples/walk_the_whole_loop.py`, #271) in every declaration file it
  writes. It wrote `tests:`, dbt's older key, while the engine it was tested
  against missed the current one (#253). Nothing here ships in the wheel.
- **The tests stop holding engine behaviour below 1.10.0**
  (`tests/test_dex_bridge.py`, `tests/test_upstream_contract.py`, #271),
  since no engine the range admits reaches it: the reprint a reconcile edit
  made below the splice, the skip where `maintain.declare` did not exist,
  and the condition on `SemanticCatalogContract`'s decline, which is now
  unconditional. `registries/engine-releases.yml` says so beside each
  release. Nothing here ships in the wheel.
- **The suite runs with `--strict-markers`** (`pyproject.toml`, #262, under
  #249's ruling 5.2), so a marker a test uses and `pyproject.toml` does not
  register is an error rather than a warning. A consumer sees no difference.
- **The comments on four constants in `dagster_dex.dex` that match what
  exmergo-dex-core returns say they fail closed** (#262, under #249's
  ruling 5.3): `_NOT_JUDGED`, `_KEY_SOURCES`, `_MISSING_COLUMNS` and
  `_UNPLACED`. A value exmergo-dex-core adds or renames can cost a declared
  key its pass and never grants one, and a value it drops leaves an entry
  that is stale and harmless. What the package does does not change.
- **The README lists the config options in a table, and a check holds it
  to the code** (`README.md`, `scripts/check_readme_options.py`, #299,
  under #249's decision 7). The table says which options name the
  project's source and which are admitted beside `artifact:`. The README
  called `declarations:` the one option admitted there, while `relations:`
  has been admitted too since #179, and now points to the table; it also
  names both metadata keys a model's table is read from, where it named
  the first alone. The check holds the table, each `yaml` example's format
  and options, each option written as `` `name:` `` in prose and those keys
  to the constants in `src/`. Docstrings in `dagster_dex.checks`, `dagster_dex.conformance`,
  `dagster_dex.dex` and `dagster_dex.project` name the constants they
  restated, and `dagster_dex.planted` reads dbt's test keys from
  `dagster_dex.declarations` in place of its own copy. What the package
  does does not change.

### Fixed

- **A `relationships` test whose `to:` is `ref('<package>', '<model>')`
  read as no join, with a note** (#294, under #250's ruling 3.1). It now
  reads as a join to `<model>`, as dbt means it and as exmergo-dex-core's
  schema-YAML reader reads it from 1.19.5, and the note is gone. So
  `ref('my_package', 'dim_date')` declares a join to `dim_date`, which
  `declarations()` returns and dex's `definitions()` carries as a foreign
  key, whether or not the asset graph builds `dim_date`, as a join to a
  `source()` names a source. **A file declaring one now gives one more
  join than before, and a consumer matching the note "declares a
  relationship to a model in another package or project" no longer finds
  it.** A version after the model's name, `ref('my_package', 'dim_date',
  v=2)`, still reads as no join with the model-version note (#250, ruling
  3.4), and a semantic model's `model:` still does not read the package
  form.

## 1.4.0 - 2026-12-09

dbt's current test spelling, in the contract and in the parser. The
conformance contract gains three cases for `data_tests:` and `arguments:`,
its builders write that spelling on request, and `dagster_dex.planted` ships
two more formats, each reading only the older spelling, so an implementer can
watch each case refuse. The parser reads a column-level `unique` beside a
composite key as a key of its own, and its notes name the dbt forms it skips.

**What it costs to move.** A pin on the major, `dagster-dex~=1.0`, admits
1.4.0, and nothing 1.3.0 offered is withdrawn. A consumer that uses the two
new planted formats or the builders' new keywords pins `dagster-dex~=1.4`,
since `~=1.3` also admits 1.3.0, which has neither. Under SECURITY.md's rule
that only the latest minor receives fixes, 1.3 receives none from this
release on. Three kinds of consumer see a difference, each told under its
entry below:

- **A subclass of `ProjectSourceContract` or `FingerprintedProjectContract`
  whose format reads only `tests:`, or only a test's inputs beside its name,**
  goes red on the case built for it (*Added*).
- **A project with a file declaring both a composite key and a column-level
  `unique`** gets one more key, and from exmergo-dex-core 1.12.5 its composite
  reads not measured where it was judged (*Fixed*).
- **A consumer matching the parsers' notes** finds new notes for dbt's newer
  semantic-layer spelling, and no longer finds the old text for a
  `relationships` test whose `ref()` names a package or a version (*Fixed*).

**Why this is a minor and not 2.0.** Nothing here breaks the seam. Every name
1.3.0 exported is still exported, two names are added to `dagster_dex.planted`
(`DataTestsBlindProject` and `ArgumentsBlindProject`), and the builders' new
parameters are keyword only, with defaults that write what they wrote before.
`src/dagster_dex/protocol.py` and `src/dagster_dex/model.py` are not the blobs
1.3.0 shipped, and no signature in either changed: each gained a check, run
when the module loads, that every name in its `__all__` is defined (#218), and
`protocol.py` reworded one sentence of `EditConflict`'s docstring (#227).
Every other module in `src/dagster_dex/` gained the same `__all__` check, and
`checks.py` and `dex.py` checks on their own constants (#218); none of them
fires on the shipped tree. #227 also rewrote docstrings in `planted.py`. The composite-key fix changes what
`declarations()` returns for one shape of file, which the owner ruled a fix
that ships in a minor (#250, ruling 5.5). The engine range and the tested pin
are where 1.3.0 left them: `git grep -h -o 'core==[0-9][0-9.]*' v1.4.0 | sort -u`
prints the one version it prints at `v1.3.0`. What moved under `src/` and in
`pyproject.toml` is listed by `git diff --stat v1.3.0..v1.4.0 -- src/ pyproject.toml`.

### Added

- **The conformance builders write dbt's current test spelling on request**
  (`src/dagster_dex/conformance.py`, #253). `a_single_key_declaration` gains
  `data_tests`, and `a_composite_key_declaration` and `a_join_declaration`
  gain `data_tests` and `arguments`, all keyword only. `data_tests=True`
  lists the tests under `data_tests:`, dbt's current key, and
  `arguments=True` writes a test's inputs under `arguments:`, the form dbt
  asks for. Each default writes what the builder wrote before, byte for
  byte, so a suite built on the builders does not change meaning (#250,
  rulings 4.1 and 4.5).
- **`ProjectSourceContract` gains cases for dbt's current spelling**
  (#253): `test_a_key_listed_under_data_tests_is_read`,
  `test_a_composite_key_with_its_columns_under_arguments_is_read` and
  `test_a_join_with_its_inputs_under_arguments_is_read`. Each writes one
  half of the current spelling and the older form of the other. The first
  two are the shapes each defect was found in here: a column's `unique`
  under `data_tests:` (#115) and a composite key's columns under
  `arguments:` (#119). The join builder writes `arguments:` by a branch of
  its own, so the join has a case too. A subclass of `ProjectSourceContract` or
  `FingerprintedProjectContract` whose format reads only `tests:`, or only a
  test's inputs beside its name, goes red on the cases built for it. That is
  the contract refusing a defect it was always meant to refuse, and not a
  breaking change, under the ruling on #200 (comment 6932697269) as #250's
  ruling 4.2 applies it.
- **Two more planted formats in `dagster_dex.planted`**
  (`src/dagster_dex/planted.py`, #253), each `DagsterProject` reading only
  dbt's older spelling, so tier 2: `DataTestsBlindProject` reads an entry's
  tests under `tests:` alone and fails exactly
  `test_a_key_listed_under_data_tests_is_read`, and `ArgumentsBlindProject`
  reads a test's inputs beside its name alone and fails exactly
  `test_a_composite_key_with_its_columns_under_arguments_is_read` and
  `test_a_join_with_its_inputs_under_arguments_is_read`.
  `tests/test_conformance.py` and the wheel step in `publish.yml`'s `build`
  hold each to exactly those tests. The two class names are new public surface, so
  the release that carries them is a minor, and **a consumer that uses them
  pins that minor**, since an older one has neither.
- **A daily run checks this package against the newest of dbt's published
  spelling** (`.github/workflows/dbt-newest.yml`, #257, under #250's rulings
  7.1, 7.2 and 8.2). Every pull request checks it against pinned revisions;
  this run reads `dbt-labs/dbt-jsonschema`'s default branch head, dbt-utils'
  latest release and dbt-adapters' latest release instead. It is red-only,
  and a red opens one issue labelled `upstream:dbt`, as does a failure of
  the `upstream main` run to fetch dbt's pinned schemas (#256's ruling).
  Nothing here ships in the wheel, so a consumer sees no difference.

### Changed

- **The examples write dbt's current test spelling** (#253, under #250's
  ruling 4.3). `run_declared_key_checks.py` and `write_project_artifact.py`
  list tests under `data_tests:` and a test's inputs under `arguments:`.
  `walk_the_whole_loop.py` writes the inputs under `arguments:` and keeps
  `tests:`, as the owner ruled on #253 (comment 7536887265): with
  `data_tests:` its leg 6 fails at exmergo-dex-core 1.8.0, the engine CI runs
  it against, whose `maintain reconcile` misses a test listed there. The
  wheel carries none of the examples, so a consumer sees no difference.
- **The `test` extra gains `jsonschema`, as a floor** (#256, under #250's
  decision 8; the floor is in `pyproject.toml`). It validates what this
  package writes in dbt's spelling against dbt's published schemas. The suite's commands now install the extra
  (`--with-editable '.[test]'`), so a command copied from an older `README.md`
  or `AGENTS.md` errors at collection on `No module named 'jsonschema'`. A
  consumer that installs only the package, or its other extras, sees no
  difference.
- **`a_semantic_definition`'s docstring no longer calls its output
  well-formed** (#256): dbt's `latest` schema requires a metric's `label` and
  a time dimension's `type_params`, which it does not write. What it writes
  does not change.
- **The whole-loop example's semantic YAML carries what dbt's `latest` schema
  requires** (#256, comment 7560951802): a `label` on the metric, `type: time`
  with `type_params` on `date_key`, and `agg` on the measure. This package
  reads none of them but `type`, and what the walk prints does not change.
- **The documents name the planted formats without counting them** (#249,
  rulings 7.5 and 7.16): `README.md`, the `dagster_dex.planted` docstring,
  `docs/design/implementing-a-format.md` and `docs/design/verification.md`.
- **The README states which of dbt's spellings the declaration files are
  read in** (#254, under #250's decision 2): a section under *Pointing dex
  at your graph* names what is read, not what is written, and links the
  kept list in `registries/dbt-spelling.yml`. `docs/design/dagster-to-dex.md`
  points to it in place of a sentence that named `not_null`, which is not
  read. What the package reads does not change.

### Fixed

- **A model declaring a composite key and a column-level `unique` was read
  as the composite alone** (#252, #131's case (g)). `parse_declarations`
  dropped the column's key and noted that "the composite wins". dbt runs
  both tests, and exmergo-dex-core's schema-YAML reader reads both: in its
  model a dbt `unique` is not a claim about the model's row identity, so it
  does not compete with the composite. The owner ruled this package aligns
  (#250, ruling 5.5). Both keys are now read, the composite first, and the
  note is gone. **A file declaring both now gives one more key than
  before**, through `declarations()` and on to dex's `definitions()`. A
  declared-key check run renders one more check for that model, and from
  exmergo-dex-core 1.12.5 reports its composite key not measured, since
  `maintain verify` checks a declared composite only when the model
  declares no single-column unique key. That is what the same two keys
  already gave when declared in two files. **Before, that composite was
  judged; now it is not measured**, so a broken composite on such a model
  reads as a warning rather than a failure, and one opted in to blocking
  no longer fails the run.
- **A file in dbt's newer semantic-layer spelling read as no semantic model
  and no metric, with no note** (#251, under #250's rulings 2.8 and 3.6).
  `parse_semantics` and `parse_declarations` now give one note per such
  file, since that spelling puts a model's semantics in the file that
  declares its columns and tests: "semantic file `<origin>` is written in
  dbt's newer semantic-layer spelling (...), a form not read yet; this
  package reads the older one, a top-level `semantic_models:` and a
  metric's `type_params:`", with "declaration" in place of "semantic file"
  for a declaration file. The parentheses name
  what marked it: a model's `semantic_model:`, a model's `metrics:`, or a
  metric with no `type_params:`, which dbt's `latest` schema requires of
  every metric. What is read does not change: the newer spelling is still
  not read.
- **A `relationships` test whose `to:` is `ref()` with a package or a
  version was noted as naming no resolvable model and column**, although it
  names one (#251, under #250's rulings 2.8, 3.4 and 3.5). It still reads as
  no join, and the note now names the form: `ref('my_package', 'dim_date')`
  gives "`<model>.<column>` declares a relationship to a model in another
  package or project, `ref()` with two names, a form this package does not
  read; ignored", and `ref('dim_date', v=2)` or `version=2`, after a
  package's name too, gives "`<model>.<column>` declares a relationship to a
  model version, `ref()` with `v=` or `version=`, which this package does
  not read; ignored". Any other target keeps the note it had. **A consumer
  matching the old note's text for these two forms no longer finds it.**
- **Two differences from exmergo-dex-core's schema-YAML reader, kept on
  purpose, are stated where they are kept** (#251, under #250's rulings
  3.3, 3.4 and 5.6). The docstring of `_relationship_target` said that
  reader reads a join to the first argument of a `ref()` with a second
  argument, which exmergo/dex `v1.19.4` does for the package form alone; it
  now says what that reader reads, and that this package reads no join from
  a model version, `dim_date.v2` there. The docstring of
  `to_project_definitions` says why every single-column key crosses with
  `not_null=False`. Each has a case.

## 1.3.0 - 2026-11-17

One addition, to the conformance surface. `EditableProjectContract` gains
three tests that refuse the three write-path defects on record, each derived
from the hook the contract already had, and `dagster_dex.planted` ships three
more formats, one per defect, so an implementer can watch each test refuse.
`ConfirmBlindProject`, which writes as though confirmed, now fails four tests
of the write contract rather than two.

**What it costs to move.** A pin on the major, `dagster-dex~=1.0`, admits
1.3.0, and nothing 1.2.0 offered is withdrawn. A consumer that uses the three
new planted formats pins `dagster-dex~=1.3`, since `~=1.2` also admits 1.2.0,
which has none of them. Under SECURITY.md's rule that only the latest minor
receives fixes, 1.2 receives none from this release on. A consumer that
imports neither `dagster_dex.conformance` nor `dagster_dex.planted` moves by
changing its pin and nothing else: no module it can reach changed apart from
the version string. Two kinds of consumer see a difference:

- **A subclass of `EditableProjectContract` runs eight tests, not five.**
  A format carrying one of the three defects goes red on the test built for
  it, which is the contract refusing what it was always meant to refuse
  (ruled on #200, below). The mixed-set test leaves a probe file beside the
  staged target, and a format that admits the prefix probe writes one in a
  sibling of its surface, so a hook that stages outside a scratch directory
  sees them.
- **A suite that holds `ConfirmBlindProject` to its failing set** sees four
  failing tests where 1.2.0 failed two.

**Why this is a minor and not 2.0.** Nothing here breaks the seam.
`src/dagster_dex/protocol.py` and `src/dagster_dex/model.py` are the blobs
1.2.0 shipped: `git rev-parse v1.2.0:src/dagster_dex/protocol.py
v1.3.0:src/dagster_dex/protocol.py` prints one hash twice, and the same holds
for `model.py`. Every name 1.2.0 exported is still exported, and no public
signature changed. The two modules that changed are `conformance.py`, which
gained three tests, four private helpers, a private constant, one import and
four passages in `EditableProjectContract`'s docstring, and rewrote the hook
docstring's sentence on a fresh scenario; and `planted.py`, which gained
three classes and the imports they use, and rewrote its docstrings. The
engine range and the tested pin are where 1.2.0 left them:
`git grep -h -o 'core==[0-9][0-9.]*' v1.3.0 | sort -u` prints the one version
it prints at `v1.2.0`. What moved under `src/` and in `pyproject.toml` is
listed by `git diff --stat v1.2.0..v1.3.0 -- src/ pyproject.toml`.

### Added

- **`EditableProjectContract` refuses the three write-path defects on record**
  (`src/dagster_dex/conformance.py`, #200). Three tests, each derived from
  what the contract's one hook, `an_edit_against_a_changed_target`, already
  returns, so no new hook:
  `test_one_conflict_refuses_the_clean_edit_beside_it` stages a clean
  create beside the conflict and checks that the refused set did not write
  it; `test_a_create_whose_target_now_exists_is_a_conflict` proposes the
  staged edit re-pinned to absence over the target the hook's human edited;
  and `test_a_key_that_only_shares_a_prefix_with_the_surface_is_refused`
  offers a key in a sibling of a declared prefix. Before this, a format that
  wrote the clean targets beside a
  conflict, did not check a create pinned to absence, or matched its surface
  by string prefix passed all five tests (measured on #191, comment
  6885835798). Measured on #200 (comment 6933204593, re-measured against the
  shipped tests in comment 6933668019): each now fails the one test built
  for it.
  - **An existing subclass carrying one of those defects goes red.** The
    owner ruled on #200 (comment 6932697269) that a new assertion on the
    existing class that turns a format red because it carries one of the
    three defects is not a breaking change: the contract is refusing a defect
    it was always meant to refuse.
  - **What the derivation assumes.** For the mixed set, the format accepts a
    create (`pinned_hash=None`) at a sibling of the key its hook stages,
    carrying that edit's content. For the create, the staged target exists
    after the human's change. For the prefix, some prefix `editing_surface()`
    declares has a sibling no declared prefix admits, which a whole-project
    surface, `"."`, does not. Where one is false, the test resting on it
    fails: with a message naming the assumption where the format answers with
    an outcome, and with the format's own exception where it raises. Nothing
    skips.
  - **The derived tests leave files where the hook staged.** The mixed-set
    test writes `<stem>_dagster_dex_contract_probe<suffix>` beside the staged
    target, and a format that admits the prefix probe writes one in a sibling
    of its surface, so a hook stages in a scratch directory, as the hook's
    fresh-scenario rule already implies.
  - **No new contract class.** The ruling was shape (d), the contract
    deriving the scenarios, and shape (e), a new class with mandatory hooks,
    for whatever (d) could not derive. The measurement found (d) reaches all
    three, so there is no remainder and tier-3 conformance stays one class.
- **Three more planted formats in `dagster_dex.planted`**
  (`src/dagster_dex/planted.py`, #200), each `EditableDagsterProject` with one
  of the three defects, made as a subclass: `HalfRefusingProject` fails
  exactly `test_one_conflict_refuses_the_clean_edit_beside_it`,
  `CreateBlindProject` exactly
  `test_a_create_whose_target_now_exists_is_a_conflict`, and
  `PrefixMatchingProject` exactly
  `test_a_key_that_only_shares_a_prefix_with_the_surface_is_refused`.
  `tests/test_conformance.py` and
  the wheel step in `publish.yml`'s `build` hold each to its one test. The
  three class names are new public surface, so the release that carries them
  is a minor.

### Changed

- **`ConfirmBlindProject` fails four tests of the write contract, not two.**
  It writes as though confirmed, so the mixed set and the create over an
  existing file are written through too: it now also fails
  `test_one_conflict_refuses_the_clean_edit_beside_it` and
  `test_a_create_whose_target_now_exists_is_a_conflict`. Its docstring,
  `tests/test_conformance.py` and the wheel runner
  say so. A consumer that holds it to exactly two failing tests sees four.
  The docstring's last sentence still said a variant would fail two; the
  cold review of this cut found it, and the old sentence is quoted under
  *How this section read before*, below.
- **The documents say what the contract reaches.** `docs/design/verification.md`'s
  table of the three defects gains this package's contract as a column, and
  its bullets on what the wheel step reaches are rewritten;
  `docs/design/implementing-a-format.md` and the README name six planted
  formats. The passages the change made false are quoted under *How this
  section read before*, below.

## 1.2.0 - 2026-11-15

Two additions to the package. `dagster_dex.checks.build_declaration_checks`
runs the declared-key check specs 1.1.0 rendered: one Dagster
`multi_asset_check` that judges each declared key through dex-core's
`maintain verify`. And `dagster_dex.planted` ships three formats built to fail
the conformance contract, two at tier 2 and one at tier 3, so an implementer
can watch the contract refuse before trusting it to pass. The release
workflow's `build` job now runs that contract from the built wheel.

**What it costs to move.** A pin on the major, `dagster-dex~=1.0`, admits
1.2.0, and nothing 1.1.0 offered is withdrawn. A consumer that uses
`build_declaration_checks`, `blocking=` or `dagster_dex.planted` pins
`dagster-dex~=1.2`, since `~=1.1` also admits 1.1.0, which has none of them.
Under SECURITY.md's rule that only the latest minor receives fixes, 1.1
receives none from this release on. Nothing moves under a consumer who
changes nothing: the one function 1.1.0 shipped whose body changed,
`declaration_check_specs`, renders every spec non-blocking unless `blocking=`
is passed, as 1.1.0 rendered them, and the modules beside it changed only by
addition, apart from one import line in `dex.py` widened to add a name. What
a consumer adopting the executor should know:

- **It needs the orchestrator and the engine to build.**
  `build_declaration_checks` needs Dagster and the `[dex]` extra installed
  when it builds, and raises `ImportError` without either, so a code location
  that builds the checks without the engine fails when its definitions load.
  It opens the engine when a check runs. `import dagster_dex.checks` still
  needs neither.
- **It judges nothing below exmergo-dex-core 1.12.5.** The `[dex]` extra's
  range stays `~=1.8`. Below 1.12.5, where verify does not judge this format,
  the engine is not opened and every check reports not measured: a WARN with
  `passed` False, never a pass. From 1.17.5 a key passes only on verify's
  `proven` coverage record for it; between the two, only once every route to
  "not judged" is ruled out.
- **Keys only, WARN by default, and nothing spends.** A declared join gets no
  check and is logged on every run. A measured failure is ERROR only for a
  claim id in `blocking`. `confirm_spend` defaults to False, so a probe the
  cost gate prices leaves its checks not measured. The checks carry no
  automation condition; scheduling a job over them is the caller's.

**Why this is a minor and not 2.0.** Nothing here breaks the seam.
`src/dagster_dex/protocol.py` and `src/dagster_dex/model.py` are the blobs
1.1.0 shipped: `git rev-parse v1.1.0:src/dagster_dex/protocol.py
v1.2.0:src/dagster_dex/protocol.py` prints one hash twice, and the same holds
for `model.py`. Every name 1.1.0 exported is still exported. The one public
signature that changed is `declaration_check_specs`, which gained a
keyword-only `blocking` with a default. `src/dagster_dex/conformance.py`
changed in its module docstring only, so no contract test changed, and a
format that passed 1.1.0's contract passes this one. The engine range and the
tested pin are where 1.1.0 left them: `git grep -h -o 'core==[0-9][0-9.]*'
v1.2.0 | sort -u` prints the one version it prints at `v1.1.0`. What moved
under `src/` and in `pyproject.toml` is listed by `git diff --stat
v1.1.0..v1.2.0 -- src/ pyproject.toml`.

### Added

- **Declared keys checked through dex-core's verify**
  (`dagster_dex.checks.build_declaration_checks`, #180, its second and third
  pull requests, with the fix for #194). `build_declaration_checks(project,
  asset_keys, ...)` returns one Dagster `multi_asset_check` over the specs
  `declaration_check_specs` renders. Each run opens one dex-core engine, on
  the caller's connection or on the connector `.dex/config.yml` names, calls
  the public `DexEngine.verify` once for the models of the selected checks,
  and yields one `AssetCheckResult` per check: passed, failed with a duplicate
  count, or not measured with dex-core's reason. Not measured is a WARN with
  `passed` False, never a pass. Each result carries its claim id, whether it
  was measured, and the engine that answered, under the metadata keys
  `checks.py` now exports (`MEASURED`, `REASON`, `DUPLICATE_COUNT`, `ENGINE`);
  the metadata never carries a row value, and a reason is dex-core's text,
  cut before it quotes the warehouse. `declaration_check_specs`
  gains a keyword-only `blocking=`, the claim ids whose checks block; a claim
  id that names no rendered spec is refused with `ValueError`.
  - **The engine coupling is still one file.** Everything that touches
    dex-core is new in `src/dagster_dex/dex.py` (`open_verify_engine`,
    `verify_declared_keys`, `KeyVerdict`, `engine_release`,
    `VERIFY_JUDGES_FROM`), public API only, which the AST walk in
    `tests/test_dex_bridge.py` reads.
  - **What a pass rests on.** From exmergo-dex-core 1.17.5 a key passes only
    on a `proven` `grain_coverage` record for it, and a note no longer
    decides a pass (#194). Below 1.17.5, a key passes only once every route
    to "not judged" is ruled out, which `verify_declared_keys`'s docstring
    lists.
  - **Where it is described and run.** The section *Declared keys as Dagster
    asset checks* in `docs/design/dagster-to-dex.md` describes it, and
    `examples/run_declared_key_checks.py` runs it under real Dagster against
    a local DuckDB warehouse in both `engine-ends` cells: every check not
    measured at the floor of the range, and measured passes and failures at
    the ceiling.
- **`dagster_dex.planted`: two formats built to fail the shipped contract**
  (`src/dagster_dex/planted.py`, part of #185). `SourceBlindProject`
  fingerprints the models alone, so a new warehouse dependency is no drift,
  and `RaisingProject` parses its declarations with no guard, so bad YAML is
  an exception. Each is `DagsterProject` with that one defect and takes its
  constructor, and each fails exactly two tests of the tier-2 contract, named
  in its docstring, while passing the rest. They ship so that an implementer
  outside this repository can watch the contract refuse in their own
  environment before trusting it to pass. The module imports no pytest. Its
  two class names are new public surface, so the release that carries them is
  a minor.
- **`dagster_dex.planted.ConfirmBlindProject`: a tier-3 format built to fail
  the write contract** (`src/dagster_dex/planted.py`, #191). It is
  `EditableDagsterProject` writing every edit as though confirmed, so a target
  a human edited after the edit was proposed is overwritten. Under
  `EditableProjectContract` it fails exactly
  `test_an_unconfirmed_write_refuses_a_target_that_moved` and
  `test_the_outcome_reports_what_happened`, and passes the other three, so
  the write contract now has a refusing arm. `tests/test_conformance.py` and
  the wheel step in `publish.yml`'s `build` hold it to those two tests, as they
  hold the tier-2 formats to theirs. `planted.py` gains a `Measures:` line for
  `EditableProject`. The class name is new public surface, which the minor
  already owed for `dagster_dex.planted` covers.
  - **Why this defect and not the three on record.** The three write-path
    defects `docs/design/verification.md` records each pass all five tests of
    the shipped `EditableProjectContract`, measured on 2026-11-14 at
    `f5eeb99`, because the contract's hook stages one edit, pinned to a file
    that exists, with a key inside the surface. Planting a defect that scenario
    catches was the owner's ruling on #191; whether the contract should stage
    the other three is #200. No contract test changed.
  - The paragraphs the change made false are quoted under *How this section
    read before*, below.
- **The contract's module docstring names the statements it measures**
  (`src/dagster_dex/conformance.py`, part of #187), one `Measures:` line each:
  the three tiers in `src/dagster_dex/protocol.py`, and
  `Fingerprint.changed_layers` in `src/dagster_dex/model.py`, which the tier-2
  contract asserts beyond the protocol. `planted.py` carries a line for the
  statement each of its defects breaks. A docstring changes nothing at
  runtime.
- **`publish.yml`'s `build` job runs the shipped contract from the built
  wheel** (part of #186). A test module kept outside `tests/`,
  `scripts/a_format_outside_the_tree.py`, wires the contracts the way the
  design guide says to, and runs from an empty directory against the wheel,
  with no engine installed. `scripts/run_the_shipped_contract_from_the_wheel.py`
  reads each test's outcome: each planted format has to fail exactly its own
  tests, read first, and `DagsterProject` has to pass the tier-2 and tier-3
  contracts.

### Changed

- **The contract's calibrations run the shipped formats.** They were two
  private formats built on the toy `CatalogProject` in
  `tests/test_a_second_format.py`, each checked against one contract test.
  They are now in `tests/test_conformance.py`, run every tier-2 contract test
  against each planted format, and require the failing set to be exactly the
  one it is built for. The toy format stays, as the design guide's worked
  example. The paragraphs the move made false are quoted under *How this
  section read before*, below.
- **`checks.py`'s module docstring says where #180's third piece is.** It
  said the documents and example come after it, which #192 made false, and
  the docstring ships in the wheel. The paragraph is quoted under *How this
  section read before*, below. A docstring changes nothing at runtime.
- **README's *Layout* says the executor needs the engine.** Its `checks.py`
  row named Dagster only, and the paragraph under the list said everything
  outside `dex.py` runs with dex-core uninstalled, which #184 made false for
  `build_declaration_checks`. The README is this release's PyPI description.
  Both are quoted under *How this section read before*, below.

## 1.1.0 - 2026-11-08

Two additions to the package, and the fixes they rest on.
`dagster_dex.checks` renders each declared key as a Dagster asset check spec,
and a `relations:` option names a model's warehouse table where its asset's
metadata does not, or names the wrong one. The `dagster` format now fills
`model_relations`, so `maintain verify` can judge its declared keys, and a
schema edit for an upper-case table lands in its lower-case declaration (what
reaches a plan still depends on the engine; see *Fixed*).

**What it costs to move.** A pin on the major, `dagster-dex~=1.0`, admits
1.1.0, and nothing 1.0.0 offered is withdrawn. A consumer that uses
`dagster_dex.checks` or `relations` pins `dagster-dex~=1.1`, since `~=1.0` also
admits 1.0.0, which has neither. Under SECURITY.md's rule that only the latest
minor receives fixes, 1.0 receives none from this release on. Four things
move under a consumer who changes nothing:

- **Each model carries its table.** The reduction reads it from the asset's
  `dagster/table_name` metadata, or the older `dagster/relation_identifier`,
  lowercased, where 1.0.0 left `ProjectModel.relation` as `None` (#179, under
  *Fixed*). So where an asset names its table, an artifact regenerated from
  an unchanged graph differs once from the one 1.0.0 wrote, and the
  definitions this format hands dex carry a note naming each model with no
  table, at every engine version.
  `fingerprint()` does not read the relation, so a drift baseline does not
  move.
- **`maintain verify` judges this format from exmergo-dex-core 1.12.5.** The
  `[dex]` extra's range stays `~=1.8`. Below 1.12.5 `model_relations` is
  filled but verify does not judge this format, as it did not under 1.0.0.
  From 1.12.5 verify judges each declared key on a model whose table is
  named, so a run that reported nothing over a broken key reports it. A step
  that gates on verify can go red on data that was already broken.
- **The check specs are the first of #180's three pull requests.** 1.1.0
  ships the specs and nothing that runs them: a spec loads into Dagster
  `Definitions` and carries a claim id, and no executor is in this release.
  Declared joins get no spec.
- **One layout that `edit_path` placed is now declined** (#141, under
  *Fixed*): two declaration files the table could name, differing by case or
  by suffix. Reconcile stores no plan for that table and reports it as
  having nowhere to land, where 1.0.0 placed the edit in `<table>.yml` when
  that file was one of the two.

**Why this is a minor and not 2.0.** Nothing here breaks the seam.
`src/dagster_dex/protocol.py` and `src/dagster_dex/model.py` are the blobs
1.0.0 shipped: `git rev-parse v1.0.0:src/dagster_dex/protocol.py
v1.1.0:src/dagster_dex/protocol.py` prints one hash twice, and the same holds
for `model.py`. Every name 1.0.0 exported is still exported, and `relations=`
is a keyword-only argument with a default. The #141 decline is the one change
a consumer could read as breaking, and it is read here as a fix: `edit_path`
returns `None`, a value it already returned, which the engine reads as
nowhere to land, and it returns it where two files are equally good evidence
and 1.0.0 picked one by spelling. No call fails and no type changes; a write
that was a guess becomes a reported refusal. The engine range and the tested
pin are where 1.0.0 left them: `git grep -h -o 'core==[0-9][0-9.]*' v1.1.0 |
sort -u` prints the one version it prints at `v1.0.0`. What moved under
`src/` and in `pyproject.toml` is listed by `git diff --stat v1.0.0..v1.1.0 --
src/ pyproject.toml`.

### Added

- **Declared keys rendered as Dagster asset check specs**
  (`dagster_dex.checks`, #180, the first of its three pull requests).
  `declaration_check_specs(declarations, asset_keys)` returns one
  `AssetCheckSpec` per declared key, attached to the asset whose key ends in
  the declared model, carrying a claim id in its metadata: a hash of the
  key's kind, model and columns, equal across reductions and changed when a
  declared column is. Declared joins get no spec while dex-core judges none
  for this format; each one is named in the result's notes, as is a declared
  key with no asset or several to attach to. Nothing here runs a check yet.
  Dagster is imported only when a spec is built, so `import dagster_dex`
  still needs neither it nor dex-core. `examples/reduce_asset_graph.py` now
  loads the rendered specs into real Dagster `Definitions`, which is where
  they meet Dagster in CI.
- **A design document on the translation from Dagster to dex**
  (`docs/design/dagster-to-dex.md`). It describes the three steps from an
  asset graph to dex-core's project types, what each channel loses and which
  note says so, the write-back path and the artifact transport, and links
  each decision to where it is made rather than restating it.
  `docs/design/README.md` gives the header convention, and
  `tests/test_design_docs.py` holds every document there to it: the header,
  the paths it describes, the `dagster_dex` names it uses, and its relative
  links. The `markdown` job now lints `docs/`.
- **A design document for implementing a second project format**
  (`docs/design/implementing-a-format.md`). It walks the tiered seam, the
  neutral model a format returns, the duty to disclose through `notes`, and
  the contracts in `dagster_dex.conformance`, including the three things they
  ask beyond the protocol, and links where the contracts stop and how dex
  finds a format. Its example is `tests/test_a_second_format.py`, a toy
  format passing the tier-2 contract in the engine-free control step, with
  two planted defects the contract is shown to catch.
- **A design document on how the package proves its claims**
  (`docs/design/verification.md`). It names each CI job and the claim it
  holds, the engine-absent control, the four axes CI runs, what dex-core's
  shipped contracts catch and what the two wheel drivers add, the guards that
  hold prose to runs, and where each guard has been shown to fail, naming
  those with no red arm. The explanation it carries moved out of `AGENTS.md`,
  which keeps the rules and points to it.
  - **The contracts' catch rate is re-measured.** The record that dex-core's
    write contracts caught two of five planted `propose_edits` defects was
    measured against dex-core 1.6.6. Re-run at both ends of the published
    range, they catch all three it named as passing, and the write-path
    driver's four recorded mutations too: the three assertions arrived in
    1.7.0. The paragraph in `AGENTS.md`, the comment in `publish.yml`, the
    write-path driver's docstring and the sentence in
    `docs/design/implementing-a-format.md`, which each said so, are quoted
    under *How this section read before*, below.
  - **`AGENTS.md` names the control step where it runs.** It said the first
    step of the `tests` job ran the suite without the engine; `tests` has been
    an aggregate with no such step since 2026-08-18, and the control is the
    `python-floor` job and the first test step of `publish.yml`'s `build`.
- **A `relations:` project option, and a `relations=` keyword on
  `DagsterProject`, `EditableDagsterProject` and both `from_asset_graph`s**
  (#179). Each maps a model name to its warehouse relation, written as plain
  dotted parts, and wins over what the asset's metadata names for that model.
  The option is admitted beside `assets:` and beside `artifact:`, where it
  corrects what the artifact carries without writing it again. A name the
  project does not build is refused, as is an empty or blank relation. The
  fix it serves is under *Fixed*.

### Changed

- **`AGENTS.md` lets a draft pull request's body be edited without a note,
  and a cold review's findings comment names its model effort.** Both
  sentences are in *Merging, the cold review and the record*, the subsection
  the organisation's repositories keep byte-identical, and both follow the
  owner's rulings of 2026-11-04. The bullet on correcting a posted claim said
  a pull request body may be corrected in place with a visible dated note,
  and said nothing of drafts. It now says a draft's body is edited freely,
  with no note of what changed, and the note applies once a pull request has
  left draft. The old sentence is quoted under *How this section read
  before*, below. The cold-review bullet now says the findings comment names
  the model effort the review ran at: medium by default, or another effort
  when one is chosen.
- **README's *Layout* lists every module, and the `[dagster]` extra's comment
  names both of its callers.** The layout listed six of the package's eight
  modules: `artifact.py`, in the package since its first commit, `1e414db`,
  was never in it, and `checks.py`, which this release adds, was not either.
  Both are listed now, with what each imports. The comment above the extra in
  `pyproject.toml` said the orchestrator is needed only by
  `DagsterProject.from_asset_graph()`, which reduces the definitions it is
  handed without importing it; `dagster_dex.checks` imports it when it builds
  a spec, and the comment names both. The layout block and the comment are
  quoted under *How this section read before*, below.

### Fixed

- **The `dagster` format names each model's table, so `maintain verify`
  judges declared keys** (`src/dagster_dex/project.py`,
  `src/dagster_dex/dex.py`, #179). `to_project_definitions` never filled
  `ProjectDefinitions.model_relations`, the map verify places a model with, so
  on this format verify judged no declared key and reported zero findings
  over broken data while its warning said the checks ran. The reduction now
  reads each model's relation from its asset's `dagster/table_name` metadata,
  or the older `dagster/relation_identifier`, the way Dagster's
  `TableMetadataSet.extract_normalized_table_name` reads it, and
  `examples/reduce_asset_graph.py` holds the two equal against real Dagster.
  The `relations` override under *Added* corrects it per model. A model with
  no relation is absent from `model_relations` and named in a note on the
  definitions.
  - **What it needs from the engine:** `maintain verify` reads this map
    through the project format seam from exmergo-dex-core 1.12.5. Below that,
    in the `~=1.8` range, the map is filled and verify does not judge this
    format at all.
  - **What it costs a consumer:** nothing, unless they run verify. A relation
    naming the wrong table makes verify judge that table, and one naming no
    table is reported as `no_relation`.
  - The `engine-ends` and `upstream main` boundary steps now install
    `duckdb`, which the #179 reproduction in `tests/test_dex_bridge.py` runs
    on from 1.12.5.
- **A schema edit for an upper-case table is placed in its lower-case
  declaration** (`src/dagster_dex/dex.py`, #141). `edit_path` used the
  warehouse table's spelling as the file stem, so on Snowflake, which reports
  an unquoted identifier in upper case, a finding on `DIM_DATE` was placed at
  `declarations/DIM_DATE.yml`, a file the project did not have, and every
  finding on the table came back advisory with no plan stored. The stem is now
  matched against the declarations the view returns without regard to case,
  under `.yml` and `.yaml` alike, as the directory is read. A table no file
  matches keeps its own spelling, as before.

  **One layout that was placed is now declined.** Two files the table could
  name, differing by case (`dim_date.yml` beside `DIM_DATE.yml`) or by suffix
  (`dim_date.yml` beside `dim_date.yaml`), are declined for that table rather
  than guessed between, where the file spelled exactly as the table used to
  receive the edit. Reconcile reports the table as having nowhere to land,
  without naming the two files.

  **What reaches a plan still depends on the engine.** Below
  exmergo-dex-core 1.10.0 a schema finding with no profiled baseline is
  advisory whatever the placement, so there only a lost key gets a plan from
  this. And what an edit does with an upper-case column inside the file is
  the engine's comparison, unchanged here: from 1.10.0 an added column is
  written as the warehouse spells it, from 1.15.2 a dropped one is matched
  without regard to case, and a test edit, for a nullability change or a lost
  key, matches the column exactly at every engine in the published range. So
  at 1.8.0 a Snowflake run with every identifier in upper case still stores
  no plan.
- **The check that `dex.py` imports public dex-core API only reads plain
  imports** (`tests/test_dex_bridge.py`). It read `from` imports only, so
  `import exmergo_dex_core._private` inside a method of `dex.py` passed it
  where the `from` form of the same import failed. `dex.py` has used `from`
  imports throughout, so nothing private was imported unseen. The walk is now
  one function, called by the test, that reads both forms, and two standing
  tests feed planted private and public imports of each form through it.
  `docs/design/verification.md`, which named the blind spot, says what the
  check reads now; its two passages are quoted under *How this section read
  before*, below.
- **Two docstrings say what the code does** (`src/dagster_dex/dex.py`,
  `src/dagster_dex/conformance.py`). `DexProject.notes` said neither tier-2
  layer has a field for notes; both are built with their notes set, and the
  method joins the two halves. `EditableProjectContract`'s conflict hook was
  contrasted with `make_unreadable_project` "on the read contract", which
  reads as a contract in `dagster_dex.conformance`; that hook is dex-core's,
  on its `ExploreProjectContract`. Comments only: the syntax tree of each file,
  docstrings removed, is unchanged. Both passages are quoted under *How this
  section read before*, below.
- **Each documented suite command has one home, in `AGENTS.md`.**
  `AGENTS.md`'s block of checks that are not pytest listed two of the three
  `examples/` steps the `suite` job runs, leaving out
  `examples/write_project_artifact.py`; it lists all three now, and its
  drivers block, which said "Run either by hand" above one command, carries
  both. `CONTRIBUTING.md` repeated the suite and driver commands, and its copy
  had fallen behind in the same way; it links to the two `AGENTS.md` sections
  instead. The README's pointer to the commands names `AGENTS.md` now, and
  the floor of `tests/test_documented_commands.py`, which required commands
  from `CONTRIBUTING.md`, requires them from `README.md` in its place. The two
  rewritten sentences are quoted under *How this section read before*, below.
- **`AGENTS.md` states the template exception by the scope it was ruled
  with.** Its note on the pull request template's label line called this
  "the one public repository that carries a template", and
  `catincloud-labs/ration` is public and has carried a pull request template
  since its first commit, `9ada7a1`. The note now says the line is cut in a
  public repository with a template, as this one is, and that the 2026-10-03
  ruling made the exception for every such repository; the template itself
  is unchanged. The sentence is quoted under *How this section read before*,
  below.

## 1.0.0 - 2026-10-24

The first stable release. From it the seam follows semantic versioning: a
breaking change to it waits for 2.0, and a consumer who depends on the contract
pins the major (README, *Status*).

**Cut on evidence, not on a date.** #57 records three criteria for 1.0, and the
owner ruled the cut once all three held at exmergo-dex-core 1.16.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)):

1. **This package's seam held through a full minor cycle.**
   `src/dagster_dex/protocol.py` is the same blob from v0.3.0 to v0.6.6
   ([#57, comment 6351610288](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6351610288)),
   and this release does not touch it.
2. **dex-core's project seam held across two consecutive engine minors**,
   1.15.0 and 1.16.0, after it moved at 1.14.0. Both of the record's methods
   read 1.16.0 as held: the three seam files compared by blob, and a census of
   every protocol class in the engine
   ([#57, comment 6389011649](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389011649)),
   under the rulings on what counts as a move
   ([#57, comment 6353370775](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6353370775)).
3. **The defect-injection floor held at 5/5** at 1.16.0, re-measured on #147
   ([#57, comment 6389016186](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389016186)).

Nothing in the package's behaviour changed for it. Under `src/`, only the
version string, one comment and one docstring changed, and `pyproject.toml`
moved only its
version, its `Development Status` classifier and the comment above it, so the
seam, the engine range and its floor are where 0.6.6 left them:
`git diff v0.6.6..v1.0.0 -- src/ pyproject.toml` shows it. The tested pin is
written outside both, and is where 0.6.6 left it too:
`git diff v0.6.6..v1.0.0 -G 'core==[0-9]' --name-only` prints nothing. The
one entry below that is not about the release itself is a test, which reaches
the sdist's `tests/` but neither the wheel nor an installed copy.

### Changed

- **The `Development Status` classifier is `5 - Production/Stable`**, where it
  was `3 - Alpha`, and README's *Status* says what that means for a consumer:
  semantic versioning from this release, a breaking change waiting for 2.0,
  and a pin on the major where the old text asked for a pin on the minor.
  **No pin below 1.0 admits 1.0.0, whether on the minor as the old text
  asked (`dagster-dex~=0.6.0`) or on the 0 major (`dagster-dex~=0.6`)**:
  move it to `dagster-dex~=1.0` to take this release, which breaks nothing
  0.6.6 offered. Under SECURITY.md's rule that only the latest minor receives
  fixes, 0.6 receives none from this release on.
- **Every other document that called the package alpha or a sketch, or
  bounded a guarantee at 1.0, now says the same as *Status***: README's
  *What this is*, which called it "a working sketch of a contract, not a
  finished integration"; its derivation guarantee under *Reaching the write
  tier over the artifact transport*, which said "stable at least until 1.0"
  and now says changing it waits for 2.0; SECURITY.md's *Supported
  versions*; CONTRIBUTING.md's opening; AGENTS.md's *What this is*; this
  file's opening; and the comment above the classifier. README's *Using the
  contract on another format* said a breaking change to the conformance
  contract was taken "while the suite has no outside implementers", and now
  says it was taken before the first release. The text each replaced is
  quoted under *How this section read before*, below. A comment in
  `__init__.py`, the same sentence in `conformance.py`'s docstring, and two
  test docstrings that said the same are rewritten in place.

### Added

- **A reconcile splice is pinned to lose only the comments on the lines it
  replaces** (`tests/test_dex_bridge.py`, #88). The test #94 added for #88
  covers `key_lost_uniqueness`, an insertion, which loses nothing, so it could
  not tell a splice from a reprint that happened to keep the comments. The new
  class covers the three schema codes upstream splices since exmergo-dex-core
  1.10.0 (`column_added`, `column_dropped`, `nullability_changed`) and names
  the comment, if any, each case is expected to lose, which is the falsifier
  #88 asked for. Each case also asserts that its edit landed: the column is
  added or dropped, or its `not_null` is removed or added. Below 1.10.0 each
  case is asserted advisory with the file unchanged. Both arms are chosen by
  installed engine minor with no skip, the same shape as #94. This change touches that test file and this changelog and
  nothing else, so the package, its seam, its engine floor and the tested pin
  do not change.

## 0.6.6 - 2026-10-21

Six fixes to the declaration parser (#131), and two to tests (#128, #136),
which reach the sdist's `tests/` but neither the wheel nor an installed copy.
Every entry is a fix. Under `src/`, only `declarations.py`, the docstring of
`DeclaredJoin` in `model.py` and the version string changed, every name added
or removed in `declarations.py` is private, and `pyproject.toml` moved only its
version, so the seam and the engine floor are where 0.6.5 left them. That was
measured at the bump, and anyone can re-run it as `git diff v0.6.5..v0.6.6 --
src/ pyproject.toml`. The tested pin is written outside both, and is where
0.6.5 left it too: `git diff v0.6.5..v0.6.6 -G 'core==[0-9]' --name-only`
prints nothing. A patch exists because an installed copy sees a fix only as a
new version. No public name, signature or dataclass field changed, but five of
the parser fixes change the keys or joins a project reports and the sixth adds
a note, and each entry says so in bold.

**One change argues for a minor, and does not decide it.** A join's
`to_model` can now name a source, as `<source>.<table>`, where 0.6.5 read a
`relationships` test whose `to:` is a `source()` as no join (that test's entry
below). A consumer that took `to_model` to name a model now meets one naming a
table the project does not build, which `DeclaredJoin`'s docstring now says.
It is not a minor here. The field is a string as it was. The new value is
reached only from a declaration 0.6.5 already noted as naming no resolvable
model and column. It is the name exmergo-dex-core's own schema-YAML reader
gives the same declaration, read at 1.8.0 and at 1.15.2 for this bump. And
this release does neither thing that made an earlier release a minor: 0.5.0
and 0.6.0 raised the engine floor, and 0.2.0 to 0.4.0, on an unchanged floor,
added to the public surface. It is a patch as 0.6.4 and 0.6.5 were, whose
fixes also changed which keys and joins a project reports.

Of the three disagreements with exmergo-dex-core's reader that 0.6.5's lead
names, two now read as that reader reads them: a bare model name in `to:`, and
a column's `unique` written twice. Of the third, a `combination_of_columns` of
`[a, 1]` or `[a, b, 1]` now reads as that reader reads it, and `[a]` still
reads as a key on `a`, kept while exmergo/dex is asked (exmergo/dex#768). A
test entry dbt refuses for its keys, which that reader reads, is still
skipped, now with a note, kept the same way (exmergo/dex#767). Those are not
the only differences 0.6.6 ships: `[a, b, '']`, which the first composite
entry below names, still reads as a key on `(a, b)` where that reader reads
`(a, b, '')`, and is not ruled.

### Fixed

- **The ASCII test passed a tracked file that did not decode as UTF-8**
  (`tests/test_ascii_only.py`, #128). It skipped the file whole, so a lone
  `0x97`, which is how cp1252 writes an em dash, passed the test written to
  refuse em dashes, and also hid any valid U+2014 elsewhere in the same file.
  The test now reads each tracked file as bytes and decodes it a line at a
  time. A line that does not decode is reported by each byte above `0x7F`
  and its offset in the file, and a tracked file that cannot be read is
  reported rather than passed. It lists files with `git ls-files -z`, so a
  file whose name git would quote, such as one holding a byte above `0x7F`,
  is read rather than skipped. The issue's four arms are now self-tests that
  go through the function the test calls, with a fifth for a line holding
  both kinds of byte. This change touches that test and this changelog and
  nothing else, so the installed package, its seam, its engine floor and the
  tested pin do not change.
- **A composite key listing something other than a column name was read as a
  key on its names alone** (#131). A `combination_of_columns` of `[a, 1]`
  read as a key on `a`, and one of `[a, b, 1]` as a key on `(a, b)`: a key on
  fewer columns than the test checks, which claims more than the test does.
  That held beside the test's name, and since 0.6.5 under `arguments:` and
  beside a `test_name:` too. exmergo-dex-core's schema-YAML reader takes a
  composite only from a list of two or more columns that are all strings, so
  it reads no key from either. Such a list now reads as no key here, and is
  noted. **A project with such a list will now report one key fewer, and a
  note it did not carry**, through `declarations()` and on to dex's
  `definitions()`. A list of one name, `[a]`, still reads as a key on `a`,
  where that reader reads none: the owner kept it here while exmergo/dex is
  asked. A list holding an empty string is not covered, because an empty
  string is a string: `[a, b, '']` still reads as a key on `(a, b)`, where
  that reader reads `(a, b, '')`. That is not ruled.
- **A `relationships` test whose `to:` is a bare model name was read as a
  join to that model** (#131). `to: customers` read as a join to `customers`,
  beside the test's name, and since 0.6.5 under `arguments:` and beside a
  `test_name:` too. dbt keeps a bare `to:` as the string and draws no edge to
  it, and exmergo-dex-core's schema-YAML reader takes `to:` only as a `ref()`
  or a `source()`, so it reads no join. Such a test now reads as no join here,
  with the note every other unread target gets: that the relationship names
  no resolvable model and column. **A project whose `to:` names a model bare
  will now report one join fewer, and that note**, through `declarations()`
  and on to dex's `definitions()`. A semantic model's `model:` is read as it
  was, a bare name included.
- **A `relationships` test whose `to:` is a `source()` was read as no join**
  (#131), and noted as naming no resolvable model and column. exmergo-dex-core's
  schema-YAML reader reads `to: source('s', 't')` as a join to `s.t`, the
  source and its table joined by a dot: beside the test's name at every
  release #131 measured, and under `arguments:` from 1.13.1 (exmergo/dex#566).
  dbt makes the test depend on that source. The same join is now read here, in
  each form this parser reads, so a join's `to_model` can name a source rather
  than a model the project builds, and `DeclaredJoin`'s docstring says so.
  **A project whose `to:` names a source will now report a join it did not
  report before, and one note fewer**, through `declarations()` and on to
  dex's `definitions()`.
- **A model declaring two composite keys was read as declaring the first
  alone** (#131). dbt runs both tests, and exmergo-dex-core's schema-YAML
  reader reads both. `maintain reconcile` reads the grain through
  `definitions()`, so with the second unread it would propose a column-level
  `unique` on one of its columns, a key the project never declared, where it
  declines that edit when the grain is read; #117's entry under 0.6.4 is the
  same defect for the prefixed spelling. Every composite key on a model is
  now read, in order. One set of columns is read once, compared without
  order or case as that reader compares them, whether it is written again in
  the same entry or in another entry or file that declares the model, as
  that reader reads across files. A column-level `unique` in the same entry
  is still dropped with the note that the composite wins. **A project
  with a model declaring two composite keys will now report a key it did not
  report before**, through `declarations()` and on to dex's `definitions()`.
- **A column's `unique` written twice was read as two keys on that column**
  (#131). Written bare twice, it was read so in 0.6.4 too, on a file dbt
  refuses. Written once bare and once by `test_name:`, or twice by
  `test_name:`, it was read so since 0.6.5, on a file dbt parses into two
  tests. exmergo-dex-core's schema-YAML reader reads one key per model and
  column, and 0.6.4 already read a `unique` written under both `tests:` and
  `data_tests:` once. A column's `unique` is now one key however often it is
  written: on a column listed twice, or in another entry or file that
  declares the model, included. **A project that writes a
  column's `unique` twice will now report one key where it reported two**,
  through `declarations()` and on to dex's `definitions()`.
- **A test entry dbt refuses for its shape was skipped with no note** (#131).
  A test written as a mapping of two or more keys with no string
  `test_name:` naming it, such as a test with its `config:` beside its name
  rather than inside it, or a `test_name:` that is not a string beside the
  test's own key, makes dbt refuse the project. The parser skipped it silently, against this
  module's rule that input it skips is noted. exmergo-dex-core's schema-YAML
  reader reads the test among the keys, on purpose (exmergo/dex#566), so the
  two still disagree here: the owner kept the skip while exmergo/dex is
  asked. The entry is still skipped, and now noted once with its keys. A
  mapping of one key, or an empty one, reads as it did. **Nothing
  a project declares changes; it gains a note for each such entry, one for
  entries alike in their keys and where they sit**, through
  `declarations()` and on to dex's `definitions()`, where `maintain
  reconcile` carries notes into its warnings.
- **The changelog test passed a version heading the release job cannot find**
  (`tests/test_packaging.py`, #136). It asserted the substring
  `## <version>`, where the `release` job in `publish.yml` greps for a line
  that starts with `## <version>` and has one space after the version, and
  runs after the upload. So a heading with no date, `## 0.6.5`, passed the test
  before the upload and gave that grep nothing after it. The test now reads
  the heading as the release job does, matching the version literally, and a
  failure names the heading it wanted. The file is read with its line
  endings as written, as grep reads it. The issue's three arms, a dated
  heading, one with no date and `## Unreleased`, are self-tests that go
  through the function the test calls, with two more that pin the line start
  and the literal version, and two that pin the line endings. This change
  touches that test and this changelog and nothing else, so nothing the
  wheel ships changes.

## 0.6.5 - 2026-10-20

One fix to the declaration parser (#119), and a re-vendored dev-tool manifest
(#129) that reaches neither the wheel nor a consumer. Under `src/`, only
`declarations.py` and the version string changed, every name added there is
private, and `pyproject.toml` moved only its version, so the seam, the engine
floor and the tested pin are where 0.6.4 left them. That was measured at the
bump, and anyone can re-run it as `git diff v0.6.4..v0.6.5 -- src/
pyproject.toml`. A patch exists because an installed copy sees a fix only as a
new version. No public name or signature changed, but the fix changes what a
project reports, and its entry says so in bold: keys and joins written under
`arguments:` or named by `test_name:`, which 0.6.4 did not read, are now read.

**Reading those two forms also reaches three older rules of this parser, so
0.6.5 ships three disagreements with exmergo-dex-core's reader that 0.6.4 did
not have** (#131). The same three rules already disagreed with the reader in
0.6.4 on the flat forms it read: `[a]`, a bare `to:`, and `unique` written
twice. What is new is the shapes below, written under `arguments:` or in a test
named by `test_name:`, where 0.6.4 agreed with every engine #131 measured
(1.8.0, 1.13.0 and 1.15.1), because it read neither form. A
`combination_of_columns` of `[a]` or `[a, 1]` now reads as a key on `a`, and
one of `[a, b, 1]` as a key on `(a, b)`, where every engine reads none. A bare
model name in a `relationships` test's `to:` now reads as a join to that model,
where every engine reads none. A column's `unique` written once bare and once
by `test_name:` now reads as two keys on that column, where every engine reads
one. #131 asks whether to align each with the reader.

### Changed

- **The vendored `scripts/power_of_ten_requirements.txt` had its header
  sentence rewritten and its `ruff` and `mypy` pins moved.** This change
  touches that file and this changelog and nothing else, so the package, its
  seam, its engine floor and the tested pin do not change. The file is the
  dev-tool manifest that the `power of ten` job and the suite's type check
  install their tools from. It sits outside the package, and it is re-copied
  byte-for-byte from the canonical copy it is vendored from rather than edited
  here. The pins moved from ruff 0.16.9 and mypy 2.3.1 to ruff 0.17.1 and
  mypy 2.4.0. The header sentence that was replaced read, verbatim:

  > Both versions are the ones the record's readings were taken with, so the
  > day-one counts it prices are the counts this action reports.

  It held while the pins were the ones the file was vendored with in #80 on
  2026-09-06, ruff 0.16.6 and mypy 2.3.1. Its ruff half stopped being true on
  2026-10-01, when #106 moved ruff to 0.16.9 and left the sentence as it was.
  Its mypy half held until this change, read on 2026-10-18 against `main` at
  `e08df43`. The two sentences that replace it name no version, so a later
  bump of the pins cannot make them false.

### Fixed

- **A test's inputs under `arguments:`, and a test named by `test_name:`,
  were read as no key and no join** (#119). dbt asks for a generic test's
  inputs under `arguments:`, the form dbt-utils' README shows for
  `unique_combination_of_columns`, and merges that mapping over the keys
  beside the test's name, `arguments` winning. A test can also be named by a
  `test_name:` key beside the rest of its mapping. The declaration parser
  read inputs only beside the test's name, and a test only by its single
  key, so a composite key or a `relationships` join written either way, or a
  column-level `unique` named by `test_name:`, was read as nothing; where an
  input was written in both places, it read the one beside the name. It now reads both forms, with
  `arguments` winning, which is the rule exmergo-dex-core's schema-YAML
  reader follows from 1.13.1 (exmergo/dex#565). **A project that writes its
  tests' inputs under `arguments:`, or names its tests with `test_name:`,
  will now report keys and joins it did not report before**, through
  `declarations()` and on to dex's `definitions()`. On the eighteen cases
  #119's readings measure, the same YAML read as an uncompiled dbt project,
  this package now agrees with exmergo-dex-core's own reader from 1.13.1,
  read at every release through 1.15.1. It stops agreeing with that reader
  from 1.8.0 to 1.13.0, which the `[dex]` extra still admits and which reads
  neither form, on the eleven of those cases that use either form. 0.6.4's
  note for a composite key nested under `arguments:`, "a form not read yet",
  is retired with the form now read. An entry with no columns in either
  place keeps the note that it declares none.

## 0.6.4 - 2026-10-12

Three fixes to the declaration parser (#115, #117, #119), in four entries
because #115's takes two. Under `src/`, only `declarations.py` and the version
string changed, every name added there is private, and `pyproject.toml` moved
only its version, so the seam, the engine floor and the tested pin are where
0.6.3 left them. That was measured at the bump, and anyone can re-run it as
`git diff v0.6.3..v0.6.4 -- src/ pyproject.toml`. A patch exists because an
installed copy sees a fix only as a new version. No public name or signature
changed, but two of the fixes change what a project reports, and each says so
in bold below: keys and joins a project declared and this package did not
read are now read, and #115's also adds two notes. The third changes one
note's text.

### Fixed

- **Every `data_tests:` list was read as nothing, with no note** (#115). dbt
  reads an entry's tests under `tests:` or `data_tests:`, its current
  spelling. The declaration parser read `tests:` alone, at every engine and
  whoever wrote the list. `maintain reconcile` writes that spelling itself.
  From exmergo-dex-core 1.10.0 it follows a file's `data_tests:` spelling and
  appends to an existing `data_tests:` list. From 1.12.7 (exmergo/dex#513) it
  also writes `data_tests:` into a file with no spelling to follow, where
  1.12.6 wrote `tests:`. Each such proposal was written and applied through
  the write tier, and the project went on describing itself as if the key
  were not declared. The parser now reads both keys, on a model and on a
  column. **A project that spells its lists `data_tests:` will now report
  keys and joins it did not report before**, through `declarations()` and on
  to dex's `definitions()`.
- **An entry declaring both `tests:` and `data_tests:` is read as the union,
  and noted with the remedy, rather than refused.** `tests` comes first, and
  an identical entry under both is read once. The note says to keep one key,
  because dbt refuses such an entry when `tests` lists anything, and dex-core
  1.12.7 refuses to edit a file that carries one. Reconcile can create one: at
  1.8.0, a `unique` added to a column with a `data_tests:` list lands in a
  separate `tests:` list beside it. A test key holding something other than a
  list or nothing is now noted and ignored, where it was ignored silently.
- **A composite key spelled `dbt_utils.unique_combination_of_columns` was
  read as no key, with no note** (#117). The declaration parser read a
  model-level composite key under the bare test name alone, under `tests:`
  and `data_tests:` both, and the prefixed name is the spelling dbt-utils
  documents for its own test. It now reads the bare name or any name ending
  in `.unique_combination_of_columns`, which is exmergo-dex-core's own rule
  for schema YAML (`exmergo_dex_core/dbt_project.py` in 1.12.7), so a prefix
  naming another package is read too. `maintain reconcile` reads the grain
  through `definitions()`, so with the key unread, at 1.8.0 and at 1.12.7, it
  proposed a column-level `unique` on a column of that grain, a key the
  project never declared, where the bare spelling declines the edit and says
  why. **A project that spells its composite keys with a package prefix will
  now report keys it did not report before**, through `declarations()` and on
  to dex's `definitions()`. The form dbt-utils' README documents, with the
  columns nested under `arguments:`, is still not read, under either spelling
  of the test name and in `tests:` or `data_tests:`. The next entry says how
  it is noted.
- **A composite key with its columns nested under `arguments:` was noted as
  declaring no columns** (#119). That is the form dbt-utils' README shows,
  and the columns are there, one level down. It still reads as no key, under
  either spelling of the test name and in `tests:` or `data_tests:`, because
  exmergo-dex-core does not read it either: its schema-YAML reader takes
  `combination_of_columns` from directly under the test
  (`exmergo_dex_core/dbt_project.py` in 1.12.7). Reading it here alone would
  make `declarations()` and dex's `definitions()` disagree about the model's
  grain. The note now says the columns are nested under `arguments`, a form
  not read yet. An entry with no columns anywhere keeps the old note,
  including one whose `arguments:` lists none. **Nothing a project declares
  changes; only that note's text does.**

## 0.6.3 - 2026-10-09

Documentation and the release path. Nothing under `src/` changed but the
version string, and `pyproject.toml` moved only its version and a comment.
That was measured at the bump with the command the second correction below
names, not carried forward, and anyone can re-run it as `git diff
v0.6.2..v0.6.3 -- src/ pyproject.toml`. The seam did not move and nothing
here is breaking. A patch exists for two reasons: an index is immutable, so
the README rewrite below reaches the package's page on PyPI only as a new
version; and this is the first release whose tag is signed (#112).

**Added.**

- **A release tag is signed by the maintainer, and the release refuses one
  that is not** (#112). The chain a stranger could check ran from the wheel to
  its PEP 740 attestation to `publish.yml` at the tag, and stopped at a tag
  object with no signature. `.github/allowed_signers` names the maintainer's
  public signing key. On a tag push, the first step after checkout in
  `publish.yml`'s `build` job runs `git verify-tag` against it and compares
  the name inside the signed tag with the ref. So an unsigned tag, a
  lightweight one, one signed by any other key, or a signed tag moved from
  another name stops the run before a test, a build or the `pypi` reviewer.
  The README's new *Verifying a release* section is the same check from a
  fresh clone. 0.6.3 is the first signed release. 0.6.2 and every tag before
  it stay unsigned, because a signature added now would vouch for them after
  the fact, not at their release. Nothing changes at install time, and commits
  are not signed.

**Changed.**

- **The README opens with what the package does for a Dagster user, and
  shows it** (#109). It is also the package's page on PyPI, so its first
  screen is the package's first screen. The first sentence is the repository's
  About line rather than a description of the format, and after the install
  comes a short excerpt of what `examples/walk_the_whole_loop.py` prints
  against a local DuckDB warehouse, with the command that prints it. The
  excerpt is a copy of output, so it is held to the run: the CI step that runs
  the example captures its output, and `scripts/check_readme_excerpt.py`
  refuses any quoted line the run did not print.
- **The README's `## Status` says only what is true now**, and the history it
  narrated is recorded here (#109). Four passages there described what earlier
  text had said. Three predate the first tag, since the repository's first
  commit already carried them, so no release made those changes; the fourth
  was made in 0.2.0. A released entry is history and is not rewritten, so all
  of it lands in this section:
  - **The entry point was inert, then registered wrong**, before the first
    tag. Status once ended *"nothing resolves it today, and an entry point
    nobody looks up is inert."* dex-core 1.6.0 added resolution for the
    `exmergo_dex_core.projects` group on 2026-08-08, through
    exmergo/dex#171, which this package's constraint shaped: a host reaching
    dex as a subprocess cannot hand an object in, so name resolution was the
    only door that worked. The paragraph announcing it then ended *"what is
    left between here and a resolvable format is packaging, not design"*,
    written before anyone had run it. Resolution found the entry point and
    refused: it named the class, and dex-core's `ProjectFactory` calls what it
    resolves with a `ProjectContext`, so the context bound to `models`. Behind
    that, a bare `DagsterProject` was refused as *"missing name, definitions"*,
    because this package says `format`/`declarations()` where the seam says
    `name`/`definitions()`. Both were fixed by registering
    `dex:project_from_context`, which wraps the project. The lesson the
    passage carried: a declared-but-unresolved extension point is not
    evidence that registration works, because there is no moment before the
    first lookup at which it can fail.
  - **A hand-counted end-to-end result**, before the first tag. Status gave a
    model count, a source count, semantic models and metrics from dex driven
    as a subprocess against a private asset graph. True where it was written,
    unverifiable anywhere else, and four numbers in a document. It was
    replaced by the table of what CI verifies on every commit, which anyone
    can re-run.
  - **An import-time figure from a private project**, removed in 0.2.0
    (#18) from the section on the two ways to name a project, the same
    defect as the hand count left standing a screen below it. What replaced
    it is where to take the number so it is true: time
    `dagster definitions list` against your own code location.

**Corrected.**

- **The 0.1.0 entry dates the entry-point fix to 0.2.0, and the published
  0.1.0 already carried it.** Read 2026-10-03 at the tag the wheel was built
  from: `git show v0.1.0:pyproject.toml` registers
  `dagster_dex.dex:project_from_context`, under a comment dating the
  correction 2026-08-08, and `git show v0.1.0:README.md` already says both
  gaps are fixed. The wheel on the index agrees: installed from PyPI, 0.1.0's
  `exmergo_dex_core.projects` entry point is
  `dagster_dex.dex:project_from_context`. The class-named registration that
  failed on first contact predates this repository's first commit (`1e414db`,
  which already registers `project_from_context`), so it was in no tagged
  tree and no wheel, and the "0.1.0" the entry says it was inert from is a
  version string that predates publication. Found while moving the README's account of the same history into the entry
  above. Dated here rather than edited there, for the reason the next
  correction gives.
- **The 0.6.2 entry's first claim - that no code path in the package changed -
  was false on the day it was written, and it shipped.** Measured after the
  release (2026-09-14): `git diff --stat v0.6.1..v0.6.2 -- src/` is five files,
  +177/-121, from two changes. The 2026-09-06 power-of-ten pass at class A
  (#80) split two functions so each reads under the ceiling, `_models_of` out
  of `artifact.loads` and `_absorb_source_tables` out of
  `declarations.parse_source_declarations`, each keeping its refusals and
  notes in the same words; the same pass typed every method of the
  conformance contracts, gave `FingerprintedProjectContract` its own
  `make_project` signature narrowed to tier 2, and put a reason on each
  `type: ignore`. The 2026-09-06 docstring change (#84, for #83) removed the
  private figure the entry does describe. `protocol.py` is byte-identical
  between the tags and no public name moved, so the sentence the entry needed
  was "no behaviour changed": the suite is green at both ends and the
  defect-injection floor was re-measured at 5/5 on the post-#80 tree (#95).
  The claim was written into this section on 2026-09-09 (#92), three days
  after #80 had moved the code, and the cut on 2026-09-14 (#97) carried it
  forward without running the diff it asserts. A released entry is history,
  so the correction is dated here rather than edited there, the same shape as
  the 0.6.1 correction in the entry below. The check that would have caught
  both is one command, run before the version bump: `git diff --stat <last
  tag>..HEAD -- src/`.

## 0.6.2 - 2026-09-14

Documentation, one docstring and a scheduled workflow; no code path in the
package changed, the seam did not move, and nothing here is breaking. A patch
exists for two reasons: an index is immutable, so the docstring correction
below reaches an installed copy only as a new version; and this is the first
cut through the release job (#62), which has to produce its GitHub Release
with no step outside bump-and-tag before that issue can close.

**Added.**

- **The two contract files now run against `exmergo/dex` `main` daily, red-only**
  (`.github/workflows/upstream-main.yml`, #74). Green is reported nowhere; red
  opens one issue labelled `upstream:dex`, de-duplicated on the failing test id
  plus, for the coverage guard, the contract it names, quoting the assertion and
  the upstream commit range since the workflow's last green run. A consumer sees
  nothing of this in the wheel: it changes when a breaking upstream change is
  discovered here, from bump day to the morning after it merges.

- **A boundary test pins what a reconcile plan does to a hand-written
  declaration** (`tests/test_dex_bridge.py`, #88). Below dex-core 1.10.0 the
  plan content is a whole-document reprint and every comment in the file is
  lost on apply - reproduced on the wheel, which is the reason a downstream
  deployment's harvest runbook carries its warning. From 1.10.0 the content is a splice into
  the original bytes and nothing is lost. Both arms are asserted, by engine
  version, with no skip, and the spliced `unique` test is read back as the same
  declared key as the reprinted one. Nothing under `src/` changed.

**Corrected.**

- **The 0.6.1 entry's first claim - that the shipped docstrings no longer quote
  private measurements - was false on the day it was written** (read
  2026-09-07). `src/dagster_dex/project.py` carried a timing taken against a
  deployment nobody outside this project can reach, in the `declarations()`
  docstring, since before 0.6.1; the change that entry describes edited the
  same file and left it (#52, #83). The figure is removed in this change. The
  design reason it illustrated stays, without a number: memoising the result
  avoids re-parsing the declaration files several times per command.
- **The same 0.6.1 entry restates a removed figure in the sentence announcing
  its removal.** A released entry is history and is not rewritten, so both
  corrections are dated here rather than edited there. The property alone was
  the claim worth publishing; the number belongs where it was taken (#83).

## 0.6.1 - 2026-08-27

Documentation only: no code path changed, the seam did not move, and nothing
here is breaking. A patch exists because an index is immutable - the
corrections below landed on `main` the day after 0.6.0 shipped, and an
installed copy only sees them as a new version.

**Changed.**

- **The shipped docstrings no longer quote private measurements.** `artifact.py`
  and `dex.py` carried ~2.6 s timings taken against a deployment nobody outside
  this project can reach. The figures are replaced by the property they
  illustrated - a live-graph reduction costs an import, whole seconds against a
  file read's milliseconds - and by where to take the number so it is true:
  time `dagster definitions list` against your own code location. The README
  had already made this move; the docstrings had not.
- **The distribution stopped describing the write tier as declined by
  design.** The write path shipped in 0.4.0; docstrings and the comment
  justifying the Alpha classifier in `pyproject.toml` still carried the older
  claim. Each site is retired in place with a date rather than deleted
  (#52, #60). The decline that remains - the artifact-only, read-only arm -
  is real and documented as exactly that.
- **The README states the format's boundary up front** - one orchestrated
  asset graph, never a sibling project in another format; where two projects
  meet, the warehouse is the join - and documents two contracts of the
  `artifact:` + `declarations:` combination: an empty declarations directory
  is accepted, because a consumer's provisioning order can create it before
  its first content, and the directory's parent becoming the project root is
  a guarantee, stable at least until 1.0.
- **The artifact-writer sketch in the README is executed by CI**
  (`examples/write_project_artifact.py` runs the same op body), so its old
  disclosure that "nothing runs it" is retired along with the gap it
  described. The schedule *values* stay placeholders on purpose: scheduling
  is a decision, and a library that made it for you would be wrong in every
  deployment that differs.

## 0.6.0 - 2026-08-26

The engine floor moves to the release that closed the grain axis's own blind
spot, and the whole-loop example gains the two legs that demonstrate what it
shipped. The seam did not move; the floor did, which is why this is a minor
and not a patch (the same reasoning as 0.5.0, one release later).

**Changed.**

- **The `[dex]` extra is `~=1.8`, from `~=1.7`.** dex-core 1.8.0 shipped the
  fix for exmergo/dex#337 -- our filing: a reconcile against a composite-grain
  declaration now declines with the combination named, where it silently
  discarded the edit before -- and `maintain grain` now verifies grains the
  project *declares* (`declared_grain_not_unique`), reading exactly the
  `declared_composite_keys` this package has supplied since 0.1.0 -- a field
  the engine read for nothing until now. The old range admitted 1.8.0 already;
  the floor bump makes the demonstration below honest, per the coherence
  guard's minor-alignment rule.
- **The tested pin is 1.8.0** at every site the coherence guard scans.

**Added.**

- **Whole-loop legs 13 and 14** (`examples/walk_the_whole_loop.py`), the first
  demonstrations of 1.8.0's arrivals against a real warehouse. Leg 13: a
  declared composite grain the data violates FIRES
  (`declared_grain_not_unique`, no baseline needed) while one the data
  satisfies is SILENT in the same call -- and the composite-wins-over-single
  authoring conflict is read off `ProjectDefinitions.notes`, where this format
  discloses it. Leg 14: `--infer-by-overlap` proposes a join between columns
  no name connects, and a column that is only a composite-grain member --
  equally contained in the same parent -- is NOT proposed. Both legs were run
  red first against 1.7.0 (leg 13 fails with zero declared findings there),
  so they demonstrably test the new engine rather than the harness. The
  reference tree carried no composite grain at all before this: the composite
  case lived only in the conformance builder, which is a fixture, not a
  demonstration.

**Cost to a consumer.** None at the seam. **The engine floor rises to 1.8.0**:
a consumer on 1.7.x stays on 0.5.0, which is exactly as tested; one already on
1.8.0 loses nothing and gains a range whose floor matches what was verified.
That floor is the breaking half and the reason for the minor.

## 0.5.0 - 2026-08-25

The range moves to the release that fixed our contract gap, and the strongest
of its new assertions is given the oracle it asks for. The seam did not move;
the engine floor did, which is why this is a minor and not a patch.

**Changed.**

- **The `[dex]` extra is `~=1.7`, from `~=1.6.4`.** dex-core 1.7.0 shipped
  the fix for exmergo/dex#328 -- the issue this package's write tier prompted --
  in exmergo/dex#336: `load()` declared on `PlacingProject`,
  six mutants from that report now failing in the shipped conformance suite,
  containment re-checked at apply. `~=1.6.4` meant `==1.6.*` and refused the
  resolver that release; the whole suite passes against it with
  `DEX_UPSTREAM_CONTRACT_REQUIRED=1` (zero contract skips), so the range was
  the only thing saying otherwise. Still a compatible-release range, per the
  *two pins* rule -- and `~=1.7`, not `~=1.6`: the latter would publish a floor
  of 1.6.0, three releases below the `PlacingProject` this write tier needs,
  so the range resolver would test a floor the package never claimed.
- **The tested pin is 1.7.0** at every site the coherence guard scans.

**Added.**

- **`a_clean_edit` on the write-tier contract class.** Upstream's optional
  hook. Without it `test_a_refused_apply_leaves_every_target_alone` checks what
  `write_edits` *reported*; with it the clean target is read directly, so a
  writer that lands half a mixed edit set while reporting nothing written is
  caught by the shipped contract rather than only by this repository's own
  six-leg driver. A create inside the surface, pinned to absence.

**Cost to a consumer.** None at the seam. **The engine floor rises to 1.7.0**:
a consumer on 1.6.x stays on 0.4.0, which is exactly as tested; one on 1.7.0
can now install `dagster-dex[dex]` at all. That floor is the breaking half and
the reason for the minor.

## 0.4.0 - 2026-08-18

The write tier becomes reachable over the artifact transport, which is the
deployment shape that had it and could not use it.

**Added.**

- **`declarations:` is admitted beside `artifact:`, and reaches tier 3.** A host
  on the artifact transport could not reach the write tier at all: `artifact:`
  returned a tier-2 project, and the four options an artifact answers for itself
  were refused beside it - so the two were mutually exclusive, and the transport
  exists precisely for hosts that cannot afford the live-graph path. One of those
  four is now admitted. `semantics:`, `sources:` and `name:` still are not.
- **`EditableDexProject` takes `extra_notes`**, appended by `notes()`. It carries
  disclosures about how a project was assembled, which the declarations cannot:
  `parse_declarations` never sees the text that lost, so it has no way to mention
  it.

**Changed.**

- **A `declarations:` directory named beside an `artifact:` SUPERSEDES the
  declaration text the artifact carries**, and the supersession is reported
  through `notes()`. The reading that would have been preferable - the artifact
  still declares, the directory only names a place - cannot be built: an artifact
  keys declarations by a bare stem, a bare stem is inside no editing surface, and
  an edit view built from those keys is empty, so every apply becomes a conflict
  on a file that plainly exists. The directory has to be read, which makes it the
  declarations. Nothing the artifact was protecting is lost - it exists to avoid
  importing a code location, and reading YAML needs no import.
- **Not breaking for any working configuration.** `artifact:` with
  `declarations:` raised a `ValueError` on every released version, so no
  deployment's behaviour moves.

**Fixed.**

- **The test guarding the refused-option set could not discriminate.** It matched
  the option's name against the whole refusal sentence, which contains the
  literal words "declarations" and "name" whichever option fired - so every arm
  passed on prose, and it stayed green for `declarations` on an unrelated error
  after the option was admitted. It now matches the phrase that names the option,
  and the set is pinned from outside instead of hand-copied into a parametrize.

**Verified.**

- `scripts/drive_the_write_path_against_the_wheel.py` runs the whole round trip a
  second time over the artifact transport - reconcile, plan, apply, and the
  written test read back as a declared key **with no artifact regenerated** -
  then requires the apply to refuse over a human's edit on that route too.
- **Calibrated by mutation, one at a time, rather than observed to pass.** Six
  defects were introduced into the finished implementation and each had to turn a
  named leg red; the table is in the pull request. One did not land where it was
  predicted to, and that is recorded on the leg rather than tidied away: keying
  the edit view by bare stem fires leg 10, not leg 11, because reconcile merges
  into the text the view hands it and an empty view yields no edit at all. Leg
  11's pin assertion is a backstop no mutation reaches.
- The artifact-built shape now reaches dex-core's own `EditableProjectContract`
  and `PlacingProjectContract`. It reached none of the three contract classes
  before: they build from in-memory text or from `assets:`, and the completeness
  gate counts contracts rather than shapes, so the hole was invisible to it.

**Known limits.**

- **This makes tier 3 reachable, not reached.** Nothing in production uses it
  yet: a deployment on the artifact transport has to mount its declarations
  directory where the reader can see it, which is a change on the deployment's
  side. "Shipped" and "exercised" are still different claims.

## 0.3.0 - 2026-08-18

The write tier. `maintain reconcile` can now propose an edit to a project in this
format, `transform apply` can write it, and a human's edit during review is
refused rather than overwritten.

### Added

- **`EditableDagsterProject`**, reaching tier 3 of this package's own seam. It
  writes into the hand-authored declaration YAML - never into the models, which
  are a reduction of a running asset graph and would be regenerated away.
- **`EditableDexProject`**, translating that onto dex-core's write tier and
  answering `PlacingProject`: `edit_path` places a `SCHEMA_YML` edit and declines
  every other kind, and `editing_surface` declares the region an edit may land
  in.
- **`ProposedEdit`, `EditOutcome`, `EditConflict`, `ProjectFile`,
  `ProjectFileView`** in `dagster_dex.protocol` - the vocabulary of the write
  path. `ProposedEdit`, `EditOutcome` and `EditableDagsterProject` are also
  importable from `dagster_dex` directly, because a caller names those to make a
  call. `EditConflict`, `ProjectFile` and `ProjectFileView` stay module-scoped: a
  caller receives them inside an outcome or a view rather than constructing them,
  and exporting a type with no consumer is a promise made for nothing.
- **`EditableProjectContract`** in `dagster_dex.conformance`, so a third format
  implementing this seam is held to the behaviour claimed here. It runs with
  dex-core uninstalled.
- **`ExternalSource.declared_in` is now populated** for a source read out of a
  directory, which means `SourceTable.path` finally carries the provenance an
  analyst sees beside a `dangling_source` finding. The field existed since
  sources landed and nothing ever assigned it.
- `tests/test_documented_commands.py`, refusing a documented command that is
  elided, unrunnable, names a missing script, or would build a `.venv`.

### Changed

- **BREAKING, on this package's own seam: `propose_edits` narrows** from
  `(edits: object) -> object` to
  `(edits: Sequence[ProposedEdit], *, confirmed: bool = False) -> EditOutcome`.
  Nothing implemented the old signature - it was deliberately vague while the
  tier was believed unreachable - so this breaks no working code, and it is
  called out because it is a published protocol. Taken now rather than carried,
  while the suite has no outside implementers.
- **BREAKING for a caller reading `notes`: a declaration read from a directory is
  keyed `<directory>/<file>`** rather than by the file's bare stem. The keys
  appear in `ProjectDeclarations.notes` and are now what `edit_path` returns, so
  a bare stem could name no honest region of the project's editing surface. Text
  passed in memory, and every artifact, are unaffected: `parse_source_declarations`
  takes the reading model from the key's stem, which is identical for a bare name.
- **Which tier a project reaches now depends on how it was built.** A live graph
  with a `declarations:` directory reaches 3; a project built from `artifact:`,
  or from a graph with no declarations directory, stays at 2. It cannot be
  otherwise: both dex-core protocols are `runtime_checkable`, so a `write_edits`
  on the shared class would have every instance claim the tier and then refuse at
  call time.

### Verified

- The core suite is green on **3.10, 3.11, 3.12 and 3.13**.
- The full suite, dex-core's shipped project contract, and the end-to-end write
  path are green against **dex-core 1.6.4, 1.6.5 and 1.6.6** - the whole range
  the `[dex]` extra admits, rather than only the version CI pins.
- `scripts/drive_the_write_path_against_the_wheel.py` drives a reconcile proposal
  through plan, apply and back out to `definitions()` against the built wheel on
  every pull request, then requires the next apply to refuse over a human's edit.

### Known limits

- **Placement presumes one model per declaration file.** Reconcile reads the
  model name from the placed key's stem, so a file declaring several models gets
  a warning and no edit rather than a guess.
- **`edit_path` takes the warehouse table**, not a model name in this format's
  vocabulary. There is no table-to-relation mapping here to translate one into
  the other, so a declaration file not named after the table it declares is not
  found.
- **The write is all-or-nothing by checking every target before writing any**,
  not by a transaction. A failure part way through the writing leaves some files
  changed. What it rules out is a conflict on one target while the others are
  written anyway.

## 0.2.0 - 2026-08-15

Reconstructed from the git history; this release shipped without notes.

- **Added `dagster_dex.artifact.dump`**, an atomic writer for a reduced project,
  so the side that has the asset graph can write one down and a side with no
  orchestrator can serve it. `artifact:` became a way to name a project in
  `.dex/config.yml`, beside `assets:`.
- Added `examples/reduce_asset_graph.py`, executed by CI - the one runnable
  demonstration had been a `python -c` blob inside YAML.
- Added `scripts/drive_dex_against_the_wheel.py`, which reads a project through
  the built distribution rather than the working tree.
- The tested engine pin moved forward a patch; the published `[dex]` extra stayed
  a compatible-release range, which is the difference that matters to a consumer.
  The exact version CI tested against is deliberately not restated here - see the
  note at the foot of this file.

## 0.1.0 - 2026-08-15

The first publication. Reconstructed from the git history.

- The neutral project model, the tiered seam, the Dagster reduction, the
  importable conformance contract, and the dex-core boundary.
- Registered against the `exmergo_dex_core.projects` entry-point group.
  **Inert from `0.1.0` until dex-core 1.6.0 began resolving that group**, at
  which point it failed on first contact: it named the class, and dex-core's
  factory calls what it resolves with a `ProjectContext`. Fixed in `0.2.0`, and
  the reason this project's rules say a declared-but-unresolved extension point
  is not evidence that registration works.

## How this section read before

This section holds text that was rewritten in place in a tracked document,
quoted verbatim under the file and section it came from, with the date it was
read dead and what it was read against. It starts with #144. It sits above the
note below, which the 0.2.0 entry points to as the note at the foot of this
file.

### `CONTRIBUTING.md`, *What review looks like*, the P2 example

Read dead on 2026-10-21, against two things that day. One was the
maintainer's ruling that an outside contributor's pull request is merged as a
squash, which `65a9d2b`, the squash of #135, had already put on `main` with
one parent. The other was the change of the repository's squash defaults to
the pull request's title and body. Before it, a squash's message was the
branch's commit messages, as `65a9d2b`'s is, so the old sentence's "a subject
lands on `main` as written" still held for it. Part of #144. It read:

```markdown
- **P2:** a statement that would be false, or permanent, once merged. A commit
  subject is one: the maintainer merges with a merge commit, never a squash,
  so a subject lands on `main` as written.
```

### `README.md`, *What this is*, its opening paragraph

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)).
Part of #57. It read:

```markdown
A working sketch of a contract, not a finished integration. It exists to make a
design argument concrete enough to disagree with: an asset graph is a perfectly
good source of project truth, and reading one does not require it to pretend to
be a dbt project first.
```

### `README.md`, *Using the contract on another format*, its last paragraph

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)):
in the present tense, in a 1.0.0 README, it reads as leave to break the
contract while it has no outside implementers, which semantic versioning
withdraws. The change it describes predates 0.1.0:
`git log -S'outside implementers' -- README.md` names the first commit, two
days before `v0.1.0`. Part of #57. It read:

```markdown
`make_project` took two arguments before external sources landed. The third
is a **breaking change to this contract**, taken deliberately while the suite has
no outside implementers rather than carried forever as an optional hook that
could be skipped - and a skipped assertion is not a passing one.
```

### `README.md`, *Status*, its opening paragraph

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)).
Part of #57. It read:

```markdown
**Alpha, and the contract may move before 1.0.** The tiered seam is a proposal,
not a settled interface: it exists to be argued with, and the argument may change
it. Pin the minor if you depend on it.
```

### `README.md`, *Reaching the write tier over the artifact transport*, the derivation guarantee

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)):
at 1.0.0 the bound it names is reached, and semantic versioning holds the
derivation until 2.0. Part of #57. It read:

```markdown
**The directory's parent becomes the project root, and that derivation is a
guarantee (stable at least until 1.0).** Keys are `<directory-name>/<file>`,
relative to the parent, and downstream tooling stores plans relative to that
root - so a plan made against one checkout applies against another only
because both derive the same root from the same configured path. A change here
relocates every stored plan's `project_dir`; it is pinned by a test in this
repository so the rule goes red where it lives.
```

### `SECURITY.md`, *Supported versions*, its last paragraph

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)).
Part of #57. It read:

```markdown
The package is alpha and the contract may move before 1.0. There is no long-term
support branch, and there will not be one until the seam settles.
```

### `CONTRIBUTING.md`, its opening paragraph

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)).
Part of #57. It read:

```markdown
Contributions are welcome. This is a small, alpha, one-maintainer project, so the
most useful thing to do first is **open an issue** - the seam is still a proposal,
and a design disagreement is worth more here than a patch to something that may
move.
```

### `CHANGELOG.md`, its opening, the paragraph on the seam

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)).
Part of #57. It read:

```markdown
**The seam is alpha and may still move.** Entries name breaking changes
explicitly, because that is the reason a consumer opens this file. Pin the minor
if you depend on the contract.
```

### `AGENTS.md`, *What this is*

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)).
Part of #57. Its last sentence read:

```markdown
Alpha - the seam is a proposal, and the argument may still change it.
```

### `pyproject.toml`, the comment above `classifiers`, its second paragraph

Read dead on 2026-10-24, against the owner's ruling to cut 1.0.0
([#57, comment 6389198587](https://github.com/catincloud-labs/dagster-dex/issues/57#issuecomment-6389198587)),
which also reads the reason it gave for Alpha, that nothing outside this
repository was known to depend on the package, as no longer holding. Part
of #57. It read:

```toml
# `Development Status :: 3 - Alpha` rather than 4/Beta: the format is verified
# end to end against a real Dagster graph and passes dex-core's own conformance
# suite, but nothing outside this repository is known to depend on it, and the
# seam is still a proposal. Alpha is what "the contract may still move" looks
# like on a project page. (This comment said "tier 3 is declined by design"
# until 2026-08-27, which had been false since 0.4.0 shipped the write path --
# the truth pass that retired that claim's four other sites did not reach this
# file. The Alpha claim never rested on it.)
```

### `AGENTS.md`, *The rule that matters most here*, the paragraph on the control step

Read dead on 2026-10-30, against `.github/workflows/checks.yml` at `ec96fe4`,
where the job named `tests` is an aggregate whose one step reads the other
jobs' results; the suite without the engine runs in `python-floor`, and in the
first test step of `publish.yml`'s `build`. It had been so since the engine
axes split the job on 2026-08-18. Its first sentence read:

```markdown
The first step of the `tests` job runs the whole suite with the engine absent.
```

### `AGENTS.md`, *The two drivers, and why passing the contracts is not enough*, the paragraph on the contracts

Read dead on 2026-10-30, against dex-core 1.8.0 at `ec96fe4`: the three
defects it names as passing the shipped contracts in full each fail them
there, and the four mutations recorded for the write-path driver do too
(`docs/design/verification.md`, *The measurement, and what it was measured
against*). It was measured on 2026-08-18 against dex-core 1.6.6, and was true
there. It read:

```markdown
**Neither is redundant with the conformance contracts.** Measured, not
assumed: five defects were introduced one at a time into `propose_edits`, and
dex-core's `EditableProjectContract` and `PlacingProjectContract` caught **two**.
All-or-nothing, a create whose pin is `None`, and segment-wise containment all
pass the shipped contracts in full. They are honest about being behavioural
rather than exhaustive; treating them as proof is the caller's mistake.
```

### `.github/workflows/publish.yml`, the comment above the write-path driver's step

Read dead on 2026-10-30, against dex-core 1.8.0 at `ec96fe4`, on the same
measurement as the `AGENTS.md` paragraph above. It read:

```yaml
      # The step above proves dex can READ a project through the wheel. It says
      # nothing about the write path, and the two conformance contracts dex-core
      # ships do not close that gap either: of five defects introduced one at a
      # time into `propose_edits`, those contracts caught two. A format treating
      # them as proof is the one making the mistake.
```

### `scripts/drive_the_write_path_against_the_wheel.py`, its module docstring, the first paragraph

Read dead on 2026-10-30, against dex-core 1.8.0 at `ec96fe4`, on the same
measurement as the `AGENTS.md` paragraph above. It read:

```text
The suite beside this one judges the write tier against dex-core's two shipped
conformance contracts, and both pass. That is not evidence that a proposal ever
reaches this format. It was measured, and the measurement is the reason this
file exists: of five defects introduced one at a time into the write path, those
contracts caught two. They are honest about being behavioural rather than
exhaustive; a format treating them as proof is the one making the mistake.
```

### `docs/design/implementing-a-format.md`, *What the contracts do not prove*, its second and third sentences

Read dead on 2026-10-30, against dex-core 1.8.0 at `ec96fe4`, on the same
measurement as the `AGENTS.md` paragraph above; written the same day from
that paragraph, before the re-measurement reached `main`. It read:

```markdown
Defects planted one at a time in this
package's `propose_edits` were mostly passed by the write-tier contracts
dex-core ships, which is why a driver runs this package's write path end to
end against the built wheel on every pull request, beside a second driver
that proves dex can read the project through it. The measurement and what
each driver proves are in
[AGENTS.md, *The two drivers, and why passing the contracts is not enough*](../../AGENTS.md#the-two-drivers-and-why-passing-the-contracts-is-not-enough).
```

### `docs/design/verification.md`, *Public API only*, its two paragraphs

Read dead on 2026-10-30, against `tests/test_dex_bridge.py` at `19a4088`,
where the check reads plain imports as well as `from` imports, through one
function that two standing tests feed planted imports of both forms. It was
true at `ec96fe4`, and re-measured at `2710425` against dex-core 1.8.0: the
plain-import plant passed and the `from` plant failed. It read:

```markdown
`TestNoPrivateImports.test_the_boundary_module_imports_nothing_private` in
`tests/test_dex_bridge.py` parses `dex.py` and reads it rather than trusting
it. It walks the syntax tree, collects every `from exmergo_dex_core... import`
statement, and refuses a module path with a segment starting `_` or an imported
name starting `_`. It also asserts that it found at least one such import, so
a walk that matched nothing cannot pass.

What it does not read: a plain `import exmergo_dex_core._x` statement (it
reads `from` imports only), and an attribute reached after import. `dex.py`
uses `from` imports throughout today. It has no standing red arm; the
positive control is the non-empty assertion. Measured on 2026-10-30 at
`ec96fe4` against dex-core 1.8.0, both arms: `from exmergo_dex_core._private
import x`, planted inside a method of `dex.py`, fails it, and
`import exmergo_dex_core._private` in the same place passes it.
```

### `docs/design/verification.md`, *Where each guard's red arm lives*, the public-API row

Read dead on 2026-10-30, on the same change as the section above. It read:

```markdown
| `dex.py` imports public API only | A planted private `from` import fails it; a plain `import` passes (2026-10-30) | recorded, here; positive control standing |
```

### `src/dagster_dex/dex.py`, `DexProject.notes`, its docstring

Read dead on 2026-10-30, against `to_transform_layer` and
`to_semantic_layer`, which each set the layer's `notes`. It read:

```markdown
"""What the two tier-2 layers could not carry, since neither has a field for it.

Both halves, in one call: a caller surfacing a snapshot to a human wants the
transform caveats and the semantic ones together, and neither
``TransformLayer`` nor ``SemanticLayer`` has anywhere to put them.
"""
```

### `src/dagster_dex/conformance.py`, `an_edit_against_a_changed_target`, its docstring, the paragraph on the hook

Read dead on 2026-10-30, against dex-core's `ExploreProjectContract`, which
defines `make_unreadable_project`, and `dagster_dex.conformance`, which does
not. It read:

```markdown
This hook is mandatory, unlike ``make_unreadable_project`` on the read
contract. A format may honestly have no unparseable state; a format that
writes into a source of truth a human can also edit always has the state
where the human got there first. One that cannot stage that scenario
cannot detect it either, and one that cannot detect it overwrites work
silently.
```

### `README.md`, *Status*, the paragraph under its table

Read dead on 2026-10-30, when `CONTRIBUTING.md`'s copies of the suite
commands were replaced by links to `AGENTS.md`. It read:

```markdown
Every row runs from a clean checkout with no access to anything private:
[CONTRIBUTING.md](https://github.com/catincloud-labs/dagster-dex/blob/main/CONTRIBUTING.md)
gives the commands, and the workflows under
`.github/workflows/` run the rest.
```

### `docs/design/verification.md`, *Documented commands*, the floor

Read dead on 2026-10-30, on the same change as the section above. It read:

```markdown
- **Its floor.** At least six commands found, from at least `AGENTS.md` and
  `CONTRIBUTING.md`, so a pattern that stopped matching cannot leave every
  other assertion vacuously true.
```

### `AGENTS.md`, *Change workflow*, the note on the template's label line

Read dead on 2026-11-01, against `catincloud-labs/ration`, which is public
and whose first commit, `9ada7a1` (2026-10-29), carries a pull request
template and two issue templates. It was true when written on 2026-10-03.
Its second sentence read:

```markdown
The shared line is identical in
every estate template by ruling and links a private issue, so here, the
one public repository that carries a template, it ends after its first
sentence (#108).
```

### `AGENTS.md`, *Merging, the cold review and the record*, the bullet on correcting a posted claim

Read dead on 2026-11-04, against the owner's ruling that day that a draft
pull request's body is edited freely, with no note of what changed, and that
the visible dated note applies once a pull request has left draft. It
entered with `aad89a3` (2026-10-12). Its second sentence read:

```markdown
A pull request body may be corrected in place, with a visible
dated note saying what changed.
```

### `README.md`, *Layout, and why the dependencies sit where they do*, the module list

Read dead on 2026-11-08, against `src/dagster_dex/` at `156d0ee`, which holds
eight modules beside `__init__.py`. Two were missing: `artifact.py`, added in
the first commit, `1e414db` (2026-08-13), and `checks.py`, added by `e538a8c`
(#181). The list was six rows from that first commit; its `project.py` row was
rewritten since, and no row was added. Its block read:

```text
model.py         the neutral model          stdlib only
protocol.py      the tiered seam            stdlib only
declarations.py  input parsing              + pyyaml
project.py       the reduction, the writer  stdlib only
conformance.py   the importable contract    + pytest
dex.py           the dex-core boundary      + exmergo-dex-core, lazily
```

### `pyproject.toml`, the comment above the `[dagster]` extra

Read dead on 2026-11-08, against `src/dagster_dex/checks.py` at `156d0ee`,
which imports the orchestrator when it builds a spec; `e538a8c` (#181) added
it. `DagsterProject.from_asset_graph()` reduces the definitions it is handed
without importing it, so the extra serves two callers. It read:

```toml
# The orchestrator, needed only by DagsterProject.from_asset_graph().
```

### `docs/design/implementing-a-format.md`, *A worked example*, the paragraph on the calibrations

Read dead on 2026-11-09, against `src/dagster_dex/planted.py` in the change
that adds it (part of #185), at base `bc003c9`. The two planted formats left
`tests/test_a_second_format.py` for the package, and the page describes them
under *Watching it refuse*. It read:

```markdown
The file ends with two calibrations, because a contract observed only to pass
has not been shown to be one
([AGENTS.md, *Verification method*](../../AGENTS.md#verification-method)). One
plants a fingerprint blind to sources and asserts that the drift assertion
fails on it; the other plants a format that parses without a guard and asserts
that the never-raises assertion fails on it. Each runs the same assertion on
the honest format first.
```

### `tests/test_a_second_format.py`, its module docstring, the paragraph on the calibrations

Read dead on 2026-11-09, for the same reason and in the same change. It read:

```text
**The two calibrations at the end are the contract going red.** A contract
observed only to pass has not been shown to be one, so each plants a defect a
second format is likely to ship and asserts that the named contract test fails
on it.
```

### `docs/design/verification.md`, *This package's contract, from the wheel*, the bullets on the refusing arm and on what it does not reach

Read dead on 2026-11-14, against `src/dagster_dex/planted.py` in the change
that adds `ConfirmBlindProject` (#191), at base `f5eeb99`. The tier-3
contract has a refusing arm from the wheel since that change, and two tier-3
classes run its tests. The two bullets read:

```markdown
- **The refusing arm is read first.** Each format `dagster_dex.planted` ships
  has to fail exactly the tests it is built to fail, with the error it is built
  to raise, and pass every other test of the tier-2 contract; the three tier-2
  classes have to run the same tests. Only then is the passing arm read:
  `DagsterProject` through the tier-2 contract and `EditableDagsterProject`
  through the tier-3 one, every test green.
- **What it does not reach.** Both planted formats are tier 2, so the tier-3
  contract has a passing arm here and no refusing one.
```

### `docs/design/verification.md`, *Where each guard's red arm lives*, the two rows on the planted formats

Read dead on 2026-11-14, for the same reason and in the same change. They
read:

```markdown
| `dagster_dex.conformance`, in `tests/test_conformance.py` | The two formats `dagster_dex.planted` ships, each held to the tests it fails; a corrected defect (2026-11-09) | standing, and recorded, here |
| The shipped contract from the wheel | The same two formats, read per test; each defect corrected, a wheel missing either module, a dropped test, an editable install (2026-11-09) | standing, and recorded, here |
```

### `src/dagster_dex/planted.py`, its module docstring, the passages naming two formats and what they wrap

Read dead on 2026-11-14, for the same reason and in the same change. The
docstring's first line, its sentences on what each format is and what passes
on it, its paragraph on what the formats wrap, and its sentence on the class
names read, in order:

```text
Two formats built wrong on purpose, to watch the contract refuse.

Each is :class:`~dagster_dex.project.DagsterProject` with one defect a second
format is likely to ship, and each takes ``DagsterProject``'s constructor. Wire
one to the contract the way you wire your own format::

assertion passes, as all of them do on ``DagsterProject``. A defect that stops

**They wrap ``DagsterProject`` rather than a toy format of their own.** A
shipped name is public surface, and a toy shipped to carry them would be a
second format to keep. So both are tier 2, and they reach the tier-1 and tier-2
contracts only: no planted defect for the write tier ships here.

Like the contract's builders, the two class names are public surface.
```

### `docs/design/implementing-a-format.md`, *Watching it refuse*, its lead paragraph, table and the paragraph after it

Read dead on 2026-11-14, for the same reason and in the same change. It read:

```markdown
the package ships two formats built wrong on purpose beside it, in
`src/dagster_dex/planted.py`. Each is `dagster_dex.project.DagsterProject`
with one defect a second format is likely to ship, and takes its constructor:

| Format | Its defect | The contract tests it fails |
| --- | --- | --- |
| `dagster_dex.planted.SourceBlindProject` | fingerprints the models alone, so a new warehouse dependency is no drift | `test_gaining_an_external_source_is_visible_as_drift`, `test_repointing_a_source_to_another_schema_is_drift` |
| `dagster_dex.planted.RaisingProject` | parses its declarations with no guard, so bad YAML is an exception | `test_malformed_input_never_raises`, `test_malformed_input_is_explained_rather_than_silent` |

Wire one to `dagster_dex.conformance.FingerprintedProjectContract` the way you
wire your own format, in the same environment, and run it: the tests in its
row fail and every other assertion passes. Both are tier 2, so they reach the
tier-1 and tier-2 contracts only, and no planted defect for the write tier
ships. The module imports no pytest, so it imports wherever the package does.
```

### `docs/design/implementing-a-format.md`, *What is promised to stay put*, the sentence on the planted formats

Read dead on 2026-11-14, for the same reason and in the same change. It read:

```markdown
So are the two formats `dagster_dex.planted` ships, and the tests each one
fails (the `src/dagster_dex/planted.py` module docstring).
```

### `.github/workflows/publish.yml`, the comment above the wheel's contract step, its passing arm

Read dead on 2026-11-14, in the same change. It was already false before it:
the tier-3 passing arm has been `EditableDagsterProject` since the step was
added (#186). It read:

```yaml
      # passing arm, `DagsterProject` through the tier-2 and tier-3 contracts,
      # reported green. A wheel missing either shipped module is red at import.
```

### `tests/test_a_second_format.py`, its module docstring, the paragraph on where the contract goes red

Read dead on 2026-11-14, for the same reason and in the same change. Its
first sentence read:

```text
**The contract going red is not here.** The two formats built wrong on
purpose ship in the package, in `dagster_dex.planted`, so an implementer can
run them from an install; `tests/test_conformance.py` holds each one to the
tests it is built to fail.
```

### `README.md`, *Using the contract on another format*, the paragraph on the planted formats

Read dead on 2026-11-14, for the same reason and in the same change. It read:

```markdown
To watch the contract refuse before trusting its green, wire one of the two
formats in `dagster_dex.planted` the same way. Each is `DagsterProject` with
one defect, and fails exactly the tests its docstring names.
```

### `src/dagster_dex/checks.py`, its module docstring, the paragraph naming #180's pieces

Read dead on 2026-11-14, against `66b5ef9`, which holds the design section
and the example `52a6008` (#192) added. It read:

```text
Two of the three pieces of #180. :func:`declaration_check_specs` renders the
specs, engine-free. :func:`build_declaration_checks` is the executor: one
``multi_asset_check`` that runs the specs through dex-core's public
``DexEngine.verify``, so each check keeps one implementation, in dex-core. The
documents and example come after it.
```

### `README.md`, *Layout, and why the dependencies sit where they do*, the `checks.py` row and the paragraph under the list

Read dead on 2026-11-15, against `66b5ef9`: `build_declaration_checks`,
which `bc003c9` (#184) added to `checks.py`, calls `dex.engine_release()`
when it builds and raises `ImportError` without exmergo-dex-core, so not
everything outside `dex.py` runs with the engine uninstalled. Found by this
release's cold review. The row read:

```text
checks.py        declared keys as checks    + dagster, lazily
```

And the paragraph's opening read:

```markdown
The engine coupling is one file. Everything else, including the conformance
suite and the whole write path, runs with dex-core uninstalled, which is what
keeps the design from being shaped by whatever the engine happens to look like
today.
```

### `docs/design/verification.md`, *This package's contract, from the wheel*, the bullets on the refusing arm and on what it does not reach, again

Read dead on 2026-11-16, against `src/dagster_dex/conformance.py` and
`src/dagster_dex/planted.py` in the change that derives three tests from the
tier-3 hook (#200), at base `4576ea4`. The two bullets read:

```markdown
- **The refusing arm is read first.** Each format `dagster_dex.planted` ships
  has to fail exactly the tests it is built to fail, with the error it is built
  to raise, and pass every other test of its tier's contract: the three tier-2
  classes run the tier-2 contract's tests, and the two tier-3 classes the
  tier-3 contract's. `SourceBlindProject` and `RaisingProject` are tier 2;
  `ConfirmBlindProject` is tier 3, and fails
  `test_an_unconfirmed_write_refuses_a_target_that_moved` and
  `test_the_outcome_reports_what_happened`. Only then is the passing arm read:
  `DagsterProject` through the tier-2 contract and `EditableDagsterProject`
  through the tier-3 one, every test green.
- **What it does not reach.** The tier-3 refusing arm is one planted format,
  and it reaches only the scenario the contract's hook stages: one edit,
  pinned to a file that exists, with a key inside the surface. The three
  write-path defects on record
  ([*The measurement, and what it was measured against*](#the-measurement-and-what-it-was-measured-against))
  each pass all five tests of the shipped `EditableProjectContract`, measured
  on 2026-11-14 at `f5eeb99`
  ([#191](https://github.com/catincloud-labs/dagster-dex/issues/191)), so none
  is planted here. `tests/test_write_tier.py` catches each of them, and dex-core's write
  contracts do too. Whether this package's contract should stage those
  scenarios is
  [#200](https://github.com/catincloud-labs/dagster-dex/issues/200).
```

### `docs/design/verification.md`, *Where each guard's red arm lives*, the two rows on the planted formats, again

Read dead on 2026-11-16, for the same reason and in the same change. They
read:

```markdown
| `dagster_dex.conformance`, in `tests/test_conformance.py` | The three formats `dagster_dex.planted` ships, each held to the tests it fails; a corrected defect (2026-11-09, 2026-11-14) | standing, and recorded, here |
| The shipped contract from the wheel | The same three formats, read per test; each defect corrected, a wheel missing either module, a dropped test, an editable install (2026-11-09, 2026-11-14) | standing, and recorded, here |
```

### `src/dagster_dex/planted.py`, its module docstring and `ConfirmBlindProject`'s, the passages naming three formats and what the tier-3 one fails

Read dead on 2026-11-16, for the same reason and in the same change. The
module docstring's first line, its sentence on the tier-3 format, and its
sentence on the class names, then the sentence in `ConfirmBlindProject`'s
docstring on what it fails, read, in order:

```text
Three formats built wrong on purpose, to watch the contract refuse.

the tier-1 and tier-2 contracts. :class:`ConfirmBlindProject` wraps
:class:`~dagster_dex.project.EditableDagsterProject`, so it is tier 3, and is
wired to ``EditableProjectContract`` through that contract's hook, which
stages a target a human edited after the edit was proposed and so builds the
directory the format writes into.

Like the contract's builders, the three class names are public surface.

    ``EditableProjectContract`` it fails exactly
    ``test_an_unconfirmed_write_refuses_a_target_that_moved`` and
    ``test_the_outcome_reports_what_happened``, each with an
    ``AssertionError``. The second is the same defect read from the outcome:
    the overwritten target is reported in ``written``, so a caller marks the
    proposal applied. A confirmed write still lands, so the override assertion
    passes.
```

### `src/dagster_dex/conformance.py`, `an_edit_against_a_changed_target`, its docstring, the sentence on a fresh scenario

Read dead on 2026-11-16, for the same reason and in the same change: six
assertions call the hook now, and three of them write. It read:

```text
**Return a freshly staged scenario on every call.** Both write
assertions use it and one of them writes, so a shared fixture would let
the second see what the first left behind.
```

### `docs/design/implementing-a-format.md`, three passages on the tier-3 hook and the planted formats

Read dead on 2026-11-16, for the same reason and in the same change. In
*The contracts and their hooks*, the sentence on the hook's fresh scenario;
in *What is promised to stay put*, the sentence on the planted formats; and
in *Watching it refuse*, the lead sentence's count, the `ConfirmBlindProject`
row, and the sentence after the table on where each format goes, read, in
order:

```markdown
human editing the target after the edit was proposed, and must stage a fresh
scenario on every call, because one of the assertions writes.

So are the three formats `dagster_dex.planted` ships, and the tests each one
fails (the `src/dagster_dex/planted.py` module docstring).

the package ships three formats built wrong on purpose beside it, in

| `dagster_dex.planted.ConfirmBlindProject` | `EditableDagsterProject`, tier 3 | writes every edit as though confirmed, so a human's edit is overwritten | `test_an_unconfirmed_write_refuses_a_target_that_moved`, `test_the_outcome_reports_what_happened` |

passes. The two tier-2 formats go to
`dagster_dex.conformance.FingerprintedProjectContract` through `make_project`;
`ConfirmBlindProject` goes to `dagster_dex.conformance.EditableProjectContract`
through `an_edit_against_a_changed_target`, which builds the directory it
writes into.
```

### `README.md`, *Using the contract on another format*, the paragraph on the planted formats, again

Read dead on 2026-11-16, for the same reason and in the same change. Its
first sentences read:

```markdown
To watch the contract refuse before trusting its green, wire one of the three
formats in `dagster_dex.planted` to its contract. Each is one of this
package's formats with one defect, and fails exactly the tests its docstring
names: two are `DagsterProject` and go to the tier-2 contract, and one is
`EditableDagsterProject` and goes to the tier-3 one.
```

### `src/dagster_dex/planted.py`, `ConfirmBlindProject`'s docstring, the sentence on a variant that drops the conflict

Read dead on 2026-11-17, by the cold review of the 1.3.0 cut (#211), against
`src/dagster_dex/conformance.py` at `0631286`: the two derived tests this
class now fails assert the target unchanged before they read the outcome, so
a variant that also dropped the conflict fails all four, not two. The
paragraph read:

```text
That it still reports the conflict is how it is built, not something the
contract holds: the outcome assertion fails on ``written`` before it reads
``conflicts``, so a variant that also dropped the conflict would fail the
same two tests.
```

### `AGENTS.md`, *Change workflow*, the title bullet and the closing-verb bullet

Read dead on 2026-11-24, against `main` at `30bfe92` and this repository's
merge settings, read with `gh api repos/catincloud-labs/dagster-dex`:
`allow_merge_commit` is false, `squash_merge_commit_title` is `PR_TITLE` and
`squash_merge_commit_message` is `PR_BODY`. Every pull request merges as a
squash, whose subject is the title with `(#N)` appended and whose message
continues with the pull request body, so no merge commit carries a title.
That the title holds no trailer, and that a close you mean goes in the body,
still holds. The title bullet's third sentence entered with `4968322`
(2026-08-23) and read:

```markdown
A PR title becomes the merge commit history
cites as `#N`; the full sentence belongs in the body.
```

The closing-verb bullet's third sentence entered with `1e2087f` (2026-11-13)
and read:

```markdown
**In a PR title, never, even when you mean it:** a
title becomes the merge commit's message and holds no `Autoclose:` trailer, so
a close you mean goes in the body with its trailer.
```

### `CONTRIBUTING.md`, *Opening a pull request*, the sentence on the title scan

Read dead on 2026-11-24, against the same commit and settings, for the same
reason. It entered with `1e2087f` (2026-11-13) and read:

```markdown
CI also scans the PR title, which the hook never
sees, and refuses a closing verb before `#N` there even with a trailer: the
title becomes the merge commit's message and holds no trailer.
```

### `.github/PULL_REQUEST_TEMPLATE.md`, *Issue references*, the comment's last paragraph

Read dead on 2026-11-24, against the same commit and settings, for the same
reason. It entered with `1e2087f` (2026-11-13) and read:

```markdown
The pull request TITLE is scanned too, and there a closing verb before `#N` is
refused outright: the title becomes the merge commit's message and holds no
trailer, so a close you mean goes in this body.
```

## Why this file names no engine version

`tests/test_pin_coherence.py` holds every `exmergo-dex-core==` pin in this
repository to one version, and it scans every tracked file. A changelog entry is
history and must not change; that guard exists precisely to make an exact pin
change on every bump. The two rules disagree, and a historical entry restating a
version is the one that loses: it would either go stale, or force a future bump
to edit a record of the past.

So entries describe what moved and leave the version to the places that state it
as a live fact - `pyproject.toml` for the published range, the workflows and
`AGENTS.md` for the tested pin. The measured range under 0.3.0 above is a
different kind of claim: it names the versions a test was actually run against on
a date, which is a result rather than a pin, and no guard has to keep it current.
