# AGENTS.md

Operating rules for AI coding agents, and for humans skimming for the sharp edges.

## What this is

One Python distribution: `dagster-dex`. A Dagster asset graph reduced to a neutral
project model, and bridged onto the `dex` engine's project seam through an entry
point. Stable from 1.0.0 - the seam follows semantic versioning, and a breaking
change to it waits for 2.0 (README, *Status*).

## The rule that matters most here

**The engine coupling is one file, and a CI step exists to prove it.**

`src/dagster_dex/dex.py` is the only module permitted to import
`exmergo_dex_core`. Everything else - the model, the protocol, the parser, and the
conformance suite - runs with dex-core **uninstalled**.

The engine-free control (the `python-floor` job in `checks.yml`, and the first
test step of `publish.yml`'s `build`) runs the suite with the engine absent.
**That control is not a speed split.** An `exmergo_dex_core` import in any
other module turns it red at collection. Merging it into a step that installs
the engine, such as the boundary step below it in `build`, would delete the
only check of the package's central claim.

`tests/test_dex_bridge.py` also walks `dex.py`'s AST to assert it imports
**public API only**, rather than trusting it. How both checks fail, and what the
AST check does not read:
[docs/design/verification.md, *The engine-absent control*](docs/design/verification.md#the-engine-absent-control).

## The names in `protocol.py` are OURS, and must not be "fixed" to match

| here | upstream (`adapters/project.py`) |
| --- | --- |
| `ProjectSource.declarations()` | `ExploreProject.definitions()` |
| `FingerprintedProject.fingerprint()` | `MaintainProject.transform_layer()` + `.semantic_layer()` |
| `EditableProject.propose_edits()` | `EditableProject.write_edits()` |

**This is not drift.** The package was designed on its own terms and owes nothing
to dex-core's model; `dex.py` is the bridge, which is why the coupling is one
file. Upstream's tier-2 shape is two methods because their `maintain snapshot`
already exposed two - a correction for *their* tree, not this one.

**The word "tier" is theirs.** It was in their storage seam before it reached the
project seam. Never describe the tiering as this package's invention.

## Tier 3 is reached by ONE class, and the split is the design

`EditableDagsterProject` implements the write tier. `DagsterProject` does not,
and must not be given the method.

**What can receive an edit is the declarations, not the models.** A model is a
node in a running asset graph, regenerated on the next run. The declared keys
and joins are hand-written, version-controlled YAML in dbt's schema-test
spelling - which is what the declaration files were already written in - so
the `unique` test `maintain reconcile` proposes lands where this package's own
parser reads it back as a declared key.

**The split cannot be a flag or a runtime refusal.** `EditableProject` and
`PlacingProject` are both `runtime_checkable`, so they match on a method being
*present*. Put `propose_edits` on the shared class and every instance claims the
tier - including one built from an `artifact:`, a JSON file carrying
`{name: text}` with no directory behind it. That instance would have to refuse
every edit at call time, and a caller learning it from an empty result that
looks like success is exactly what the tiers exist to prevent.

So `project_from_context` picks the class: a **`declarations:` directory** gets
the editable one, and everything else does not. `tests/test_dex_bridge.py` asserts
all four cases.

**This used to read "a live graph *plus* a `declarations:` directory"; the live
graph is no longer part of it.** A `declarations:` directory named beside an
`artifact:` reaches tier 3 too, which made the write tier reachable for the
deployment shape that had it and could not use it. The tier still turns on
having somewhere for an edit to land; the graph is no longer the only way to
have one.

**Two directory contracts, stated because consumers build on them.**

- **A missing directory is refused by name and an EMPTY one is accepted at the
  full tier.** The asymmetry is deliberate: a provisioning order can create the
  directory before its first content arrives, and a missing directory means a
  wrong path, an empty one a true state. Tightening the empty arm is a
  breaking change to that order, not a tidier default.
- **The directory's PARENT is the project root.** Keys are
  `<directory-name>/<file>` relative to it and downstream tooling stores plans
  relative to it, so changing the derivation relocates every stored plan's
  `project_dir`.

Both are pinned in `tests/test_dex_bridge.py`; the pins are the guarantee's
home, so a change goes red here rather than in a consumer.

**The directory SUPERSEDES the declaration text the artifact carries, and it
has to. Do not "fix" this into the artifact keeping its declarations.** That was
proposed first and cannot be built:

- An artifact keys declarations by a **bare stem**, and must keep doing so - it
  has no directory to have come from, and inventing one is the fabricated
  provenance `ExternalSource.declared_in` exists to avoid.
- `_within` is segment-wise, so a bare stem is **inside no surface**.
- So an edit view built from the artifact's text is **empty**: every edit pins
  against a file it believes absent and every apply is a conflict on a file that
  plainly exists. Refused on every write, forever - worse than declining the tier.

The supersession is disclosed through `notes()`, with both arms: an artifact
carrying no declarations loses nothing, and claiming a loss that did not happen is
the same defect pointing the other way. And the cost argument never covered
declarations - `artifact:` exists to avoid importing a code location, and reading
YAML needs neither an import nor an orchestrator.

**Placement answers one kind and declines the rest.** `SCHEMA_YML` resolves;
every other `EditKind` is `None`, and that is a complete answer rather than a
partial implementation - upstream's protocol names this exact shape as what it
was built for. Two consequences to know before changing anything here:

- `edit_path`'s `model` is the **warehouse table**, not our model name. Since
  #179 a model carries its relation where the `relations` option names one,
  or the asset's metadata does under a key in
  `dagster_dex.project._TABLE_NAME_KEYS`, but placement does not translate
  through it: the table name is used as the file stem, and translating would
  move where a write lands, which #179 did not rule. The stem is matched
  against the declarations **without regard to case** (#141), since Snowflake
  reports `DIM_DATE` for a `dim_date.yml`, under each suffix
  `dagster_dex.dex._YAML_SUFFIXES` holds alike. Two files the table could
  name, differing by case or by suffix, make
  `SCHEMA_YML` `None` for that table: neither is evidence for one over the
  other.
- Reconcile reads the model name out of the placed key's **stem**, so placement
  presumes **one model per declaration file**. A file declaring several gets a
  warning and no edit, which is upstream refusing to guess.

**Two dead reasons, so nobody re-derives them.** This section used to call the
decline structural, since a reduction has no source of truth that can receive
an edit - retracted in the code on 2026-08-09 and left standing here
regardless. Then it stayed declined because dex could not route an edit to a
non-dbt format; both blockers this package filed (`exmergo/dex#257`,
`exmergo/dex#258`) closed on 2026-08-11 under our own merged
`exmergo/dex#263`.

## `load()` was required by two callers and declared by no protocol - fixed upstream, lesson kept

`transform.plans.plan` calls it to pin each edit against the file it would
change, and `maintain.commands` calls it before reconcile builds a proposal.
Until dex-core 1.7.0 neither `EditableProject` nor `PlacingProject` declared
it and no shipped conformance contract exercised it; this package filed that
as `exmergo/dex#328`, and 1.7.0 declared `load()` on `PlacingProject` (their
argument: both call sites reach it only for a placing format).

=> **The lesson outlives the gap: a format can pass every assertion upstream
ships and fail at the first real reconcile.** `EditableDexProject.load()`
predates the declaration - it exists because the callers need it, not because
the contract asked.

The suite asserts the read-only arm's decline **negatively** - `not
isinstance(project, EditableProject)` - so reaching tier 3 by accident is caught
rather than congratulated. `PlacingProject` is declined the same way on that arm
and separately, because it sits *beside* the tiers rather than inside them:
`tier_of() == 2` says nothing about it.

## Sharp edges

- **Sources are NOT graph dependencies.** `model_refs` is filtered to *built*
  models, because the engine's `model_refs` is the `ref()` graph. A dependency on
  something the project does not build is not a ref; what it might be instead is
  reported in `notes` rather than guessed at.
- **`notes` is the disclosure channel, and it is load-bearing.** Both layers
  carry it. A lossy mapping that cannot disclose itself is the failure it exists
  to prevent: an empty `files` compared against an empty `files` reads as "no file
  drift" rather than as "this cannot be checked here".
  - **Both halves need a loud arm and a quiet arm. This was got wrong once and
    is now guarded - do not undo the guard.** Dropping `notes=` from the
    `SemanticLayer` constructor once left an entire suite green, because every
    semantic assertion read the standalone `semantic_layer_notes()` function,
    not the layer object the value is set on. => **Assert on the layer, not on
    the function that feeds it.** A test that reads the source of a value
    cannot see it failing to arrive at the destination.
    - Both layers carry both arms in `tests/test_dex_bridge.py`, asserted on
      the layer, and the guard has been shown to fire
      ([docs/design/verification.md, *Notes asserted on the layer*](docs/design/verification.md#notes-asserted-on-the-layer)).
      A new test would be a second copy of a working one.
- **`path` is `None`, never `""`.** The empty string was an undocumented
  sentinel, named as one by the release that made the field optional. A
  regression test guards it, because `""` validates fine and would go unnoticed.
  - It is not always `None`. `ExternalSource.declared_in` existed and was
    never set, so the mapping carried a field absent by construction; a source
    read out of a directory now names the file it came from. Text handed over
    in memory still gets `None`, and must: a bare model name is not a place.
- **A declaration key is `<directory>/<file>`, and it was the bare stem.** The
  three source mappings use it as an origin label in notes - except
  `parse_source_declarations`, which reads it as **the name of the model doing
  the reading**. That parser takes the key's stem, so a bare model name and a
  file key give the same answer. Widen the key without that and every source in a
  working project is attributed to a model the graph does not build.
- **The `exmergo_dex_core.projects` entry point is live as of dex-core 1.6.0**,
  and was inert before it for as long as nothing looked the group up. That is the
  origin of this repository's most-repeated lesson and the reason several tests
  exist that look redundant: they check the *resolution*, not the registration.

## Running the suite

Three steps. From the repository root:

```bash
# 1. the control -- no orchestrator, no engine
uv run --no-project --with-editable '.[test]' --with pytest==8.4.1 \
  python -m pytest tests --ignore=tests/test_dex_bridge.py \
  --ignore=tests/test_upstream_contract.py

# 2. the boundary, against the real engine
uv run --no-project --with-editable '.[test]' --with pytest==8.4.1 \
  --with exmergo-dex-core==1.10.0 --with sqlglot==30.13.0 \
  python -m pytest tests --ignore=tests/test_upstream_contract.py

# 3. dex-core's own project contract
DEX_UPSTREAM_CONTRACT_REQUIRED=1 uv run --no-project --with-editable . \
  --with pytest==8.4.1 --with exmergo-dex-core==1.10.0 --with sqlglot==30.13.0 \
  python -m pytest tests/test_upstream_contract.py -p no:cacheprovider
```

Plus the checks below, which are not pytest and do not share a CI job: the
type check, the first three `examples/` commands and the README excerpt
check that reads the third one's output run in `suite`, the fourth `examples/`
command runs in each cell of `engine-ends`, and the two power-of-ten commands
run in `power of ten` (`suite` and `power of ten` are the literal `name:` of a
job in `checks.yml`, and `engine-ends` is the id of the job named
`dex-core <version>`). Until 2026-09-07 this line read "Plus two checks that
are not pytest, and both run in the same CI job", while the block beneath it
held five commands across two jobs - both halves were false (#83). Until
2026-10-30 it named two `examples/` commands, while `suite` ran three.

```bash
# the py.typed claim, actually checked -- at the FLOOR, not the newest interpreter.
# The type checker's version is read from the manifest Dependabot moves, never
# typed here (the coding standard's rule: a pin with no mover is frozen)
uv run --no-project --with-editable . \
  --with-requirements scripts/power_of_ten_requirements.txt --with types-PyYAML \
  python -m mypy

# the coding standard, read at class A over `src` -- strict typing, ceiling 10,
# 40 statements -- and at class B over the vendored copies, by the vendored
# checker; its self-test first, then the check. Same manifest.
uv run --no-project --python 3.10 \
  --with-requirements scripts/power_of_ten_requirements.txt \
  python scripts/test_check_power_of_ten.py
uv run --no-project --python 3.10 \
  --with-requirements scripts/power_of_ten_requirements.txt \
  python scripts/check_power_of_ten.py --tree . --class-a src \
  --class-b "scripts/check_closing_keywords.py scripts/check_deploy_label.py \
  scripts/check_hook_mode.py scripts/check_power_of_ten.py scripts/check_pr_title.py \
  scripts/check_pull_request_target.py scripts/check_third_party_pins.py \
  scripts/check_verification_section.py"

# the reduction against REAL dagster objects
uv run --no-project --with-editable . --with 'dagster>=1.13' \
  python examples/reduce_asset_graph.py

# the scheduled-artifact sketch's mechanics, against real dagster objects
uv run --no-project --with-editable . --with 'dagster>=1.13' \
  python examples/write_project_artifact.py

# the WHOLE loop against a real (DuckDB) warehouse -- the orchestrator, the
# engine and a warehouse at once -- and the README's quote of its output, held
# to what this run printed
uv run --no-project --with-editable . --with 'dagster>=1.13' \
  --with exmergo-dex-core==1.10.0 --with sqlglot==30.13.0 --with duckdb \
  python examples/walk_the_whole_loop.py | tee whole-loop.txt
python scripts/check_readme_excerpt.py whole-loop.txt

# the declared-key checks run by real Dagster against a DuckDB warehouse, with
# the newest engine the [dex] range admits: the ceiling cell of `engine-ends`.
# The floor cell is this with the engine `scripts/resolve_engine_range.py`
# resolves as the floor, which judges no key on this format
uv run --no-project --python 3.13 --with-editable '.[dex]' --with 'dagster>=1.13' \
  --with sqlglot==30.13.0 --with duckdb \
  python examples/run_declared_key_checks.py
```

**An elided command is worse than a missing one: it returns the answer you
were looking for.** The second line used to end `python -c "..."`, with the
ellipsis standing in for a script. That command runs, exits 0, and checks
nothing - `...` is a bare `Ellipsis`, so Python evaluates it and succeeds. A
reader copying it saw the exit code CI produces and had installed an
orchestrator to evaluate a constant. Every command in this file is runnable
verbatim now, which was checked by running all of them. What
`tests/test_documented_commands.py` holds every documented command to is in
[docs/design/verification.md, *Documented commands*](docs/design/verification.md#documented-commands).

**The Dagster step exists because everything else uses fakes.** The suite must
run without an orchestrator, so the `examples/` steps in `suite`, and the
declared-key checks step in `engine-ends`, are the only checks against real
Dagster objects. The `[dagster]` extra was declared and installed by nothing
until the first of them, the reduction step, existed.

**The README quotes the whole loop's output, and CI holds the quote to the
run.** Change a leg's printed line and the README excerpt moves in the same
change. How the quote is held, and where the checker is shown to go red:
[docs/design/verification.md, *The README's output excerpt*](docs/design/verification.md#the-readmes-output-excerpt).

`--with-editable` is not optional - without it every test errors at collection
on `No module named 'dagster_dex'`. Never `uv run --python X` without
`--no-project`; it recreates a `.venv` here.

## The two drivers, and why passing the contracts is not enough

`scripts/drive_dex_against_the_wheel.py` proves dex can READ a project through
the published distribution. `scripts/drive_the_write_path_against_the_wheel.py`
proves a `maintain reconcile` proposal reaches the write path, becomes a stored
plan, is written through this format, changes what the project declares, and is
REFUSED when a human edited the file behind a second plan. Both run in
`publish.yml`'s `build` job, which runs on every pull request.

**Keep both, though the conformance contracts now catch every write-path
defect on record.** Measured on 2026-10-30 at both ends of the published range
(1.8.0 and 1.16.6), dex-core's `EditableProjectContract` and
`PlacingProjectContract` fail on each of the seven: the three that got past
them at 1.6.6, and the write-path driver's four. The drivers' claim is the
route a host takes - the built wheel, the entry-point scan and dex's own
reconcile, plan and apply - which no contract takes. The measurement, the
engine each half of it ran against, and what each driver's legs assert:
[docs/design/verification.md, *What the shipped contracts catch, and what the drivers add*](docs/design/verification.md#what-the-shipped-contracts-catch-and-what-the-drivers-add).

Run either by hand:

```bash
uv run --no-project --with-editable . \
  --with exmergo-dex-core==1.10.0 --with sqlglot==30.13.0 \
  python scripts/drive_dex_against_the_wheel.py

uv run --no-project --with-editable . \
  --with exmergo-dex-core==1.10.0 --with sqlglot==30.13.0 \
  python scripts/drive_the_write_path_against_the_wheel.py
```

**The write-path driver bails after leg 1 when the tier is not reached**, on
purpose: do not remove the bail. It runs the round trip twice, legs 1-6 on the
live-graph path and legs 7-15 on the artifact transport; the second half is not
a copy to be deleted.

**The bail bounds what calibration can prove.** A mutation can be shown to fire
only the earliest leg it breaks, so scope a calibration mutation to one route,
or it proves nothing about the other. Leg 11's pin assertion is a backstop no
mutation reaches. => **An assertion written for a defect is not evidence the
defect is caught there.** Why, leg by leg:
[docs/design/verification.md, *What the drivers add*](docs/design/verification.md#what-the-drivers-add).

## The Python floor

`requires-python = ">=3.10"`, matching Dagster's own supported range. Verified
rather than assumed: the core suite is green on 3.10, 3.11, 3.12 and 3.13.

**The `[dex]` extra cannot install on 3.10** - `exmergo-dex-core` requires
`>=3.11`. That is a supported configuration, not a hole: on 3.10 you get the
model, the reduction, the conformance contract and `artifact.dumps`, enough to
write a reduced project that a machine on 3.11+ reads with the engine. The
artifact transport exists for exactly that split, so **the floor is set by the
core, not by the heaviest extra.** Do not raise it to match the extra.

**`DEX_UPSTREAM_CONTRACT_REQUIRED=1` is what makes step 3 a signal.** Without
it the file skips itself when the upstream contract is unimportable - right at a
desk, wrong in CI, where an unrun file and a passing file look identical. The
guards beside it, for a skipped criterion and for a contract nobody declined:
[docs/design/verification.md, *When upstream's contract is missing, skipped or grown*](docs/design/verification.md#when-upstreams-contract-is-missing-skipped-or-grown).

**These three used to be described as "matching CI exactly", and since
2026-08-18 they do not.** CI runs the control on four interpreters and the
engine at more versions than these three commands do
([docs/design/verification.md, *The axes CI runs*](docs/design/verification.md#the-axes-ci-runs)).
The three are still the right thing to run at a desk - the fastest path to the same
failures - but a green local run is a weaker claim than a green pipeline, the
opposite of what the old sentence implied.

To reproduce an axis locally, resolve the ends the way CI does rather than typing
versions in, and substitute one into steps 2 and 3:

```bash
python scripts/resolve_engine_range.py
```

Step 2 at an engine from 1.12.5 also needs `--with duckdb`, as `engine-ends`
carries. That is where `maintain verify` first reads this format, and the
reproduction from #179 in `tests/test_dex_bridge.py` runs on a local DuckDB
warehouse there. It skips below 1.12.5, and from 1.12.5 a missing `duckdb`
fails rather than skips, so a forgotten install reads red.

## What CI runs that these three do not

**A step that has to be remembered is not a control.** The promises
`requires-python = ">=3.10"` and the `[dex]` extra's compatible-release range
were both asserted in prose and verified by a hand-run matrix at each release,
so both are now jobs. What each job proves, and how it fails:
[docs/design/verification.md, *The axes CI runs*](docs/design/verification.md#the-axes-ci-runs).

- **`python-floor`** runs the engine-free control on 3.10, 3.11, 3.12 and 3.13.
  The list is written out on purpose: `>=3.10` is open-ended, so there is nothing
  to resolve, and adding an interpreter is a decision about what is claimed.
- **`engine-ends`** runs the boundary suite, the upstream contract and the
  declared-key checks example under real Dagster at the floor and the ceiling of
  the published range, **resolved rather than listed** by
  `scripts/resolve_engine_range.py`. Never replace it with a hand-written list:
  that is a registry making a claim about a moving set - when upstream
  publishes a patch the promise widens, the matrix does not, and nothing goes
  red.
- **`suite`** keeps the exactly-pinned steps. It is not folded into
  `engine-ends`: the exact pin and the published range are two different
  claims (see the two-pins section below), and folding them would delete one.
  It also keeps the literal `exmergo-dex-core==` strings where
  `test_pin_coherence.py` can see them; a `${{ matrix.version }}` expression is
  not a pin, so templating those steps would have shrunk that guard's corpus by
  two sites with no count changing to show it.
- **`upstream main`** (its own file, `.github/workflows/upstream-main.yml`) runs
  the boundary file and the upstream contract against `exmergo/dex` **`main`**,
  daily, **red-only**: green is reported nowhere, and red opens one issue here
  labelled `upstream:dex`. A failure there to fetch dbt's pinned schemas,
  which `tests/test_dex_bridge.py` validates each edit against, is not
  exmergo/dex's, and files under `upstream:dbt` instead (#256's ruling). It
  lives outside `checks.yml` so a moving `main` can
  never redden a pull request; do not move it in. Its de-duplication key, its
  fail-closed arm and its forced reds:
  [docs/design/verification.md, *The unreleased head*](docs/design/verification.md#the-unreleased-head-red-only-and-it-files).
  Reproduce the axis at a desk:

  ```bash
  DEX_UPSTREAM_CONTRACT_REQUIRED=1 uv run --no-project --with-editable '.[test]' \
    --with pytest==8.4.1 --with sqlglot==30.13.0 --with duckdb \
    --with 'exmergo-dex-core @ git+https://github.com/exmergo/dex@main#subdirectory=packages/dex-core' \
    python -m pytest tests/test_upstream_contract.py tests/test_dex_bridge.py -p no:cacheprovider
  ```

- **`dbt newest`** (its own file, `.github/workflows/dbt-newest.yml`) runs the
  dbt checks, which every pull request runs against pinned revisions of dbt's
  published files, against the **newest** of each, daily, **red-only**, and
  red opens one issue here labelled `upstream:dbt` (#257; #250, rulings 7.1,
  7.2 and 8.2). Its own file, so a moving dbt can never redden a pull request
  and `upstream main` stays about exmergo/dex; do not merge the two. A red is
  a case the owner rules on its issue, and a pin moves only in the change
  that applies the ruling (#250, ruling 8.3). Its keys and its forced reds:
  [docs/design/verification.md, *dbt's newest*](docs/design/verification.md#dbts-newest-red-only-and-it-files).
  Reproduce the axis at a desk, resolving the newest first:

  ```bash
  uv run --no-project --with-editable '.[test]' \
    python scripts/dbt_spelling.py --out dbt-revisions.json
  DBT_SPELLING_NEWEST=dbt-revisions.json uv run --no-project --with-editable '.[test]' \
    --with pytest==8.4.1 --with exmergo-dex-core==1.10.0 --with sqlglot==30.13.0 \
    python -m pytest tests/test_dbt_spelling.py tests/test_dbt_spelling_writes.py \
    tests/test_dex_bridge.py -p no:cacheprovider
  ```

**The cross-product is one named cell, not a matrix**: the engine axis runs on
the newest claimed interpreter (`--python` on its steps, moved together with
the `python-floor` list), so "the floor of the range on the newest
interpreter" - the cell this paragraph used to name as deliberately untested -
runs on every push. The rest of the product stays not run: the intermediate
interpreters never meet the engine here, stated rather than left for a green
matrix to imply.

**The job named `tests` is an aggregate, and the name is load-bearing.** It is a
required status check on an organisation ruleset, matched by context string. A
`strategy.matrix` on a job called `tests` renames its contexts to `tests (3.10)`
and so on, and the required context never reports - a required check that
never reports never passes, so every pull request waits on it. The gate would
go stuck rather than red. Renaming it means editing the organisation ruleset in
the same change.

## The dependency pin, and why there are two of them

- **Published** (`pyproject.toml`, the `[dex]` extra): `exmergo-dex-core~=1.10`,
  i.e. `>=1.10, ==1.*`. Minors and patches move, the major boundary does not.
  **Was `~=1.6.4` until 0.5.0** (1.7.0 shipped the fix for our exmergo/dex#328
  and `==1.6.*` refused it), **`~=1.7` until 0.6.0** (1.8.0 shipped the fix
  for our exmergo/dex#337, and the whole-loop legs that demonstrate it need
  the floor to admit nothing older) **and `~=1.8` through 1.4.0**
  (#271: the conformance builders' `data_tests=True`, from 1.4.0,
  works end to end only from 1.10.0, where `maintain reconcile` follows a
  test listed under `data_tests:`, and the whole-loop walk writes that
  spelling). Each floor raise is why its release is a minor, not a patch --
  a consumer on the older engine stays on the older package.
- **Tested** (CI and the commands above): `exmergo-dex-core==1.10.0`, exactly.
  - This line used to read ``==1.6.4``, naming the version without the
    package. That put it **outside** `tests/test_pin_coherence.py`, which
    matches on the package name: the one sentence here stating the tested
    version was the one site nothing checked, and would have gone stale at the
    first bump unseen. Found by the bump. Fixed by making the sentence
    guardable rather than loosening the guard, since a looser pattern would
    have to match a bare `==1.6.5` anywhere and would find versions of
    unrelated things.
  - **It is the demonstrated pin, and one of three engine axes, not the only
    version the package runs against.** `engine-ends` runs the boundary suite
    and the upstream contract at the resolved floor and ceiling of the published
    range on every push, and `upstream main` runs them daily against the
    unreleased head. A grep for version literals sees only this axis, because
    the other two hold no literal by design (a matrix expression and a git URL).
    Reading such a grep as the whole matrix is how #89 came to say the package
    was tested nowhere above this version, on a day the ceiling cell had already
    caught 1.11.0 (#86). The pin moves when the floor moves, and the floor moves
    when the package needs something the newer engine ships.

**These disagree on purpose.** This package is a plugin whose host resolves it
through an entry point, so an `==` pin in published metadata would make every
dex-core release uninstallable alongside it until this package re-released. The
version the mapping was verified against belongs where demonstrations live, not
imposed on every consumer's resolver. Do not "fix" the mismatch by aligning them.

The floor is load-bearing: below dex-core 1.6.0 the `exmergo_dex_core.projects`
group is not resolved at all, so the package would install and silently never be
found.

## Packaging

- `Typing :: Typed` and `src/dagster_dex/py.typed` ship **together or not at all**.
  The classifier alone is a claim a type checker cannot act on; the marker alone is
  invisible on the project page. The release workflow asserts the marker is in the
  built wheel.
- `version` in `pyproject.toml` and `__version__` in `__init__.py` are two
  hand-maintained strings. A test asserts they agree, and the release workflow
  asserts both agree with the tag.
- The release is tag-gated on `v*`. Publishing is a deliberate act, not the tail of
  a merge, and the `pypi` environment holds the tag at a required reviewer before
  anything is uploaded.
- **`0.1.0` is published** (2026-08-15, from `v0.1.0`). That makes the version bump
  mandatory for every release after it: an index refuses a version it already
  holds, so a tag cut without one stops at the workflow's match gate.
- **A `v*` tag is signed by the owner (`git tag -s`), and a step in `build`,
  before any test or build, refuses one that does not verify against
  `.github/allowed_signers`, or whose own name is not the ref's** (#112).
  Commits are not signed. Tags up to `v0.6.2` stay unsigned because a
  signature added now would vouch after the fact. **The reason #112 first
  gave is dead, so do not re-derive it:** re-cutting would NOT change what
  their attestations name, which is the ref and the commit, never the tag
  object (read off the 0.6.2 wheel's certificate). Two things in that step
  look like gaps and are not, so do not "fix" them (the step's comment gives
  the reasons). It has **no `git fetch` of the tag**: checkout already
  delivers the signed tag object bound to `github.sha`, and a forced re-fetch
  would undo that. And the file is **not the trust anchor**: it comes from the
  tagged commit just as the workflow does, and a stranger anchors on the
  account's key on GitHub (README, *Verifying a release*). A key rotation
  edits that file in the same change, the way its header says, and registers
  the new key on the account as a signing key first: the step before the tag
  check (#266) runs on every pull request and refuses a file holding a key
  GitHub does not list for the account `.github/CODEOWNERS` names as the
  owner of `*`.
- The rehearsal is the `rehearse` job in the same workflow: `workflow_dispatch`
  only, TestPyPI, with its **own** `testpypi` environment and publisher - a Trusted
  Publisher matches on environment name, so the two identities cannot share one. It
  stamps a `.dev<run number>` version, because an index refuses a filename it
  already holds and a rehearsal you can only run once is no use on the second
  attempt. **Run it for any change to the upload path**; a plain version bump does
  not need it. Read the preamble at the head of `.github/workflows/publish.yml`
  before changing any of this.
- **The upload step is `pypa/gh-action-pypi-publish`, and the build step is still
  uv.** That split is the whole reason for the action: uv does not generate PEP 740
  attestations, only uploads ones something else made. Provenance attaches AT
  UPLOAD and index files are immutable, so a release that ships without it cannot
  be repaired, only superseded. Both jobs read the provenance back off the index
  and assert it names this repository, `publish.yml`, and the environment they ran
  in - presence alone would pass an attestation signed by anyone.

## Verification method

A control observed only to pass has not been shown to be a control. Each move
below was paid for here:

- **Calibrate on both arms first.** Before reading an instrument's answer, show
  it fire on a planted defect and stay quiet on a clean case, each shaped like
  the defect it is for. A plant it cannot match shows only that the search ran;
  a refusal on a day nothing could pass calibrates nothing.
- **A count is not an attribution.** Before a number names a cause, map it to
  the identities it counts and ask what else gives that reading; the count
  matching the prediction is the least likely to be checked.
- **Independence lives in the premise, not the author.** A second check sharing
  the first one's assumption agrees for the same reason. Vary the method: parse
  another way, or enumerate a superset and subtract.
- **Empty and blind are the same input.** An empty list, a zero or a missing
  line is also what an unauthorised, filtered or never-run read returns. Before
  reading absence, run a positive control: a query that must return something.
- **A probe does not emit or perform what it observes.** A read that prints an
  alert's marker fires the alert; a write sent to learn a contract does the act.
  Print counts, labels and timestamps; learn a write's contract from
  documentation or a disposable subject.

## Change workflow

- **Branch per change** off `main`. Never commit to `main` directly.
- **Conventional commits** (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) with a
  body explaining *why*.
- **A title is a git artifact. PR and issue titles take the commit form:**
  `type(scope): summary` - lowercase after the colon, one clause, at most 100
  characters, no trailing period. A PR title lands in the commit that history
  cites as `#N`; the full sentence belongs in the body. Issues take the type
  their fix would take; an issue arguing a fork rather than naming work is
  `argument:`. Probe PRs say `probe:` - a type, not an exemption.
  - Guarded by the estate's `pr-title` guard, vendored as
    `scripts/check_pr_title.py` and run by the `pr title` job in `checks.yml`,
    advisory rather than ruleset-required. It could not run here as a shared
    action (a public repository cannot resolve an action in a private one), so
    the rule was held by this text alone until 2026-08-27; it is now vendored
    and byte-compared from the private side, the way the other two checks
    crossed the boundary. Do not edit the vendored copy here.
  - Passing the guard is not the convention. The owner reads the title, so it
    is clear and concise, not a thesis: it says what was done to what, in plain
    words and the diff's own nouns, with no contrast clause, no *no X*
    phrasing, no identifier the change itself introduces in the lead, and no
    imperative the owner could take as addressed to them. A title about an
    agent rule names the artifact and the actor. A `fix:` title names the
    process that misbehaves today, its actor, and what it does after the
    change. An `argument:` title is *whether X*, X being the decision in the
    governing document's words. A filing in a repository outside the
    organisation keeps this form as closely as that repository allows. A pull
    request is retitled rather than a pushed commit amended. Ruled by the owner
    from 2026-10-08 to 2026-10-10. In practice titles run about 70 characters,
    and measuring the length before creating one catches a title over the cap.
- **A pull request carries exactly one `deploy:` label.** It says what merging
  does to a box, which is a fact about the change. Merging deploys nothing
  here: publication runs on a `v*` tag (`publish.yml`), never on a merge, so
  `deploy:none` is the usual value, and a pull request that owes a tag after
  it merges is `deploy:by-hand`. None is unclassified and reads red; two is
  two claims about one merge and reads red. The `review:` clock is applied
  by hand and read by no guard.
  - Guarded by `scripts/check_deploy_label.py` in the `pr-hygiene` job, its
    self-test first. It is a **vendored copy**, byte-compared from the private
    side like the checks above. **Never edit it here.** Run it by hand with
    `python scripts/check_deploy_label.py --labels-json '["deploy:none"]'`.
  - A red is cleared by applying the label: the job listens for `labeled` and
    `unlabeled` and re-runs by itself. The red run stays on the commit beside
    the green one; read the latest run of the job.
  - Advisory, not ruleset-required: count the required contexts with
    `gh api repos/catincloud-labs/dagster-dex/rules/branches/main` before
    assuming a red here blocks a merge.
  - Dependabot is exempt by author, and the exemption prints its closing
    condition at every firing: a `labels:` key in `.github/dependabot.yml`.
  - **The template's label line is the estate's shared line with its link
    sentence cut, and nothing else changed.** The shared line is identical in
    every estate template by ruling and links a private issue, so in a public
    repository with a template, as this one is, it ends after its first
    sentence (#108). Ruled 2026-10-03 on the private side (constellation #214,
    comment 5973354633), as an exception to "the identical line yields to
    nobody", for every such repository. The line beneath it is this
    repository's own: the two values above, and what a contributor from a fork
    should expect. Do not re-add the link, and do not merge the two lines: the
    first stays a byte-identical prefix of the shared one.
- **Never put a `close` / `fix` / `resolve` verb immediately before `#N`** in a
  commit message or PR body unless you mean it - including in a sentence warning
  against doing it, and including inside backticks. Only *adjacency* fires, so
  "part of #N" and "refs #N" are safe. When you do mean it, add an
  `Autoclose: #N` trailer enumerating exactly what closes. A PR title is refused
  even when you mean it: it becomes part of a commit's message and holds no
  trailer, so a close you mean goes in the body.
  - Guarded by `scripts/check_closing_keywords.py`, as a `commit-msg` hook and
    again in CI, where the `closing keywords` job scans the PR body, the PR
    title and every commit message. **Enable the hook per clone - it does not
    install itself - unless the clone already sets a hooks directory.** If
    `git config --get core.hooksPath` prints a value (it reads every scope, so
    a global setting counts), keep it: that hooks directory is expected to run
    `.githooks/commit-msg` itself, and if its `commit-msg` does not, add that
    call there. Otherwise run `git config core.hooksPath .githooks`. The
    command sets this clone's value with no warning, replacing a local one and
    overriding a global one, so on a clone that had a directory it stops every
    other hook that directory ran here (#172). This section is the rule's one
    home; `CONTRIBUTING.md` and the header of `.githooks/commit-msg` point
    here.
  - Check a draft before pushing: `python scripts/check_closing_keywords.py <file>`
- `scripts/check_closing_keywords.py` is a **vendored copy**, present so the
  hook works offline. CI diffs it against its source and fails on drift. **Never
  edit it here.**
- **The estate's coding standard is read here at class A:** `src` is class A
  because a failure there reaches a stranger, the consumer of a published
  wheel. Cyclomatic ceiling 10, at most 40 statements a function, strict
  typing, no recursion, no `while True`, no `global` or `nonlocal`, no mutable
  default argument, no blind `except`, and no call or load by a name computed
  at run time. The vendored copies under `scripts/` are class B - ceiling 15,
  60 statements, the type checker's default - named one by one in the job,
  since the rest of that directory is this repository's own code; a copy that
  misses a class B ceiling is fixed at its source. The rest of `tests/`,
  `scripts/` and `examples/` is class C at ceiling 15. The checker is vendored
  the way the guards above are, since a public repository cannot resolve a
  private action: `scripts/check_power_of_ten.py`,
  `scripts/test_check_power_of_ten.py` and
  `scripts/power_of_ten_requirements.txt` are vendored copies, byte-compared
  against their source from the private side. The `power of ten` job in
  `checks.yml` runs them, and it is a required check on `main` (read with
  `gh api repos/catincloud-labs/dagster-dex/rules/branches/main`). **Never
  edit them here.**
  The manifest is the one place `ruff` and `mypy` are pinned, for the suite's
  type-check step too, and `.github/dependabot.yml`'s `pip` entry moves it.
  - The check is the **one reader of suppressions**: a deviation is a `noqa`
    or a `type: ignore[code]` that names the rule with its reason on the same
    line; one that is unused or gives no reason is red, and under strict typing
    an unused `type: ignore` is red too. No `predates ADR-0042` marker stands in
    this tree and the ratchet refuses the first one added. The two class C
    `main`s (`examples/walk_the_whole_loop.py`, the write-path driver) carry a
    reasoned `C901` deviation: each is one ordered walk of legs, and the order
    is the artefact.
  - **One class A deviation from the computed-name rule stands, and it is the
    design:** the `assets` option's loader in `dex.py` imports the module the
    option names. A registry keyed by a name the user writes cannot be a
    constant; it runs the user's own code in the user's own process.
  - **`power-of-ten.json` at the root declares what `src`'s own suite reads.**
    Rule 3 is `none`. `src` reads files the user hands it, inside the user's
    own process. It also judges declared keys from `maintain verify`'s
    result, which dex-core built from a warehouse, but that read is
    dex-core's: `src` receives a result object in process and opens no
    connection, so it holds no channel to another node to bound. The day
    `src` reads from another owner of state itself, that declaration is
    false, and the same change lists the read and names its reader. Rule 5 names
    `tests/test_load_time_checks.py`, whose `PLANTS` table holds one wrong
    fact per load-time check in `src`, and which also walks `src` so a check
    added with no plant reads red. A load-time check is an explicit `raise`
    at the module's top level, never an `assert`.
- **Every pull request here is merged as a squash,** the owner's and a bot's
  as well as an outside contributor's, by the public arm of the subsection
  below's bullet *When the owner says merge*. The owner ruled the squash for
  an outside contributor's pull request on 2026-10-21 (#144), and for every
  pull request in the organisation's public repositories on 2026-11-23.
  - An outside contributor is a person who is not the owner. A bot, such as
    Dependabot, is not one.
  - The branch's commits do not land on `main`, and the subsection below says
    how one that a record cites is named and re-read. What the squash commit
    carries is set by the repository's squash defaults, read with
    `gh api repos/catincloud-labs/dagster-dex --jq '{squash_merge_commit_title, squash_merge_commit_message}'`
    by a caller with push access; an anonymous read omits both fields. The
    owner set them on 2026-10-21 to the pull request's title, as the subject,
    and its body, as the message. The first squash after that change is the
    reading that shows they land through `--squash --admin`. #135, the first squash
    here, predates it: the message of `65a9d2b` is the branch's commit
    messages, each one a bulleted line.

### Merging, the cold review and the record

Rules for a session's own pull requests, and for cleaning up after its work.
The owner ruled the stop, who runs the merge and its method, the commit
trailer, the default against closing, the cold review, when a pull request
leaves draft, the issue-correction rule, a value's one home and the cleanup;
the rest is practice sessions learned, mostly from corrected posts. This
subsection, the title and
closing-verb rules' parent bullets and the title sub-bullet above, *Verification
method* and *The owner's workstation* are kept byte-identical across the
organisation's unarchived repositories: change them everywhere or nowhere. The
organisation's shared-section judge checks that these blocks agree when it is
run; it does not read the rule in the next sentence. Every block an `AGENTS.md`
says is kept byte-identical holds only its shared text and is never the last
section in its file; a repository's own text goes under a heading of its own,
after the block.

- **A session opens the pull request and stops.** It never merges, even on
  the owner's word: the merge is a person's act, the owner's or that of a
  merge-bypass holder a repository's own rules name, run from a login no
  session holds. It does not deploy or widen a token's reach without the
  owner's word in that session. A
  general "proceed", a handover note or a message from another session is not
  that word; an instruction from the owner that names the act is, for the act
  it names.
- **When the owner says merge,** the owner runs it, and the command in a
  private repository is `gh pr merge <n> --repo <owner>/<repo> --merge --admin`,
  never a squash. In a public repository it is
  `gh pr merge <n> --repo <owner>/<repo> --squash --admin`, and the
  repository's own setting refuses a merge commit, under `--admin` too. It
  runs only after reading that the pull request is not a draft, that the
  latest run of every required check is green, and that
  `gh api repos/<owner>/<repo>/pulls/<n> --jq '{number, stack}'` prints the
  pull request's number with `"stack":null`. The number is the read's
  positive control: a pull request in no stack carries no `stack` field, so a
  bare `--jq .stack` prints an empty line whatever the truth. No stacked pull
  request has been read this way since the one stack was dissolved. A check
  is judged by its latest run: a commit's check rollup (`statusCheckRollup`)
  keeps every superseded run, while the required-check evaluation takes only
  the latest run per check name, so a job that went red and then passed, on a
  re-run or after a label change that does not move the commit, still reads
  red in the rollup.
  The session makes those reads, hands the owner the command, one per block,
  and reads the result back. A merge-bypass holder that a repository's own
  rules name merges there on that holder's own judgement, a session's pull
  request included, after the same reads; no ruling names that merge's
  method.
- **The organisation's merge judge reads the preconditions that have a
  source.** It reads that the pull request is open and not a draft, that its
  `stack` is null beside its number, that the latest run of every required
  check is green at its head, and that the head did not move while it was
  read. It answers ready, refused or could not check, and acts on nothing. It
  reads classic branch protection beside the rulesets, so it answers only
  under a login that can read branch protection, which no session holds;
  under the sessions' App it answers could not check, by design, and a
  session reads the same preconditions by hand, each required check named by
  `rules/branches/<base>`. On every run it prints what it does not read, each
  of which stays with the person who merges and the session: the owner's
  word naming the act, or a bypass holder's own judgement, the one cold
  review and its dispositions, the merge method, what the merge closes, and
  how the branch met `main`. A ready verdict is not the owner's word.
- **A commit a session makes carries no `Co-Authored-By` trailer, and
  nothing in its place.** Its author, the sessions' App, says who made it,
  and the App's own page on GitHub says what it does. Where a tool adds the
  trailer by default, the tool's setting is changed rather than the trailer
  removed by hand: on the owner's workstation, Claude Code's
  `attribution.commit`, which the workstation's installer writes.
- **A squash lands the pull request's title and body on `main`, and not its
  branch commits.** In a public repository, which squashes, the body's evidence
  is in `main`'s history, and a branch commit that a body, a review, a comment
  or an edge-case record names is named with its pull ref beside it,
  `pull/<n>/head`, and is re-read after `git fetch origin pull/<n>/head`, since
  a clone of `main` does not hold it.
- **A merge closes nothing by default.** The owner's rule is that a pull
  request does not close an issue without a clear reason. The body carries
  `Autoclose: none`, and the issue is closed by hand once the reading its
  done-when names exists. When there is a reason, such as the merge itself
  being the done-when, the closing verb and the `Autoclose: #N` trailer go
  together.
- **One cold review per pull request, before it leaves draft or merges.**
  Where the pull requests of a round or a sweep, a pin sweep included, carry
  one change across repositories, one review over all of them is each one's
  review. A review starts once the latest run of every required check is green
  at each head it covers, or its brief says which check is red and why the
  review starts anyway. The reviewer shares none of the author's context and
  is not an automated review command: it gets the pull request number, the
  issue or ruling it builds against, this file's binding sections and the
  commands to run, and runs them against the head and against `main`. Its
  findings are posted as a comment on the pull request, or for a round or a
  sweep on the issue that carries it, which each pull request links where its
  visibility allows. That comment names the effort the review was briefed at,
  medium by default, and the effort the reviewer reports, where that differs.
  Each finding is closed as taken, with the fixing commit, or declined, with
  the reason, against the review's own checks re-run at the new head, in that
  comment or in a dispositions comment after it. A second review happens only
  when the owner asks for one.
- **A pull request leaves draft when its code is ready, not when its slot
  comes.** It opens as a draft, so its cold review comes before it leaves.
  Ready means its one cold review is dispositioned, the latest run of every
  required check is green at its head, and nothing its body lists as owed
  before it leaves draft is open. The session that built it takes it out of
  draft once that holds, and says so on the pull request. `draft` means the
  code is not ready; the merge's slot lives on its day card and its row on the
  [estate board](https://github.com/orgs/catincloud-labs/projects/1), never in
  the draft flag. Leaving draft removes the last lock GitHub enforces against
  a bypass merge of a green pull request, the owner's or a named holder's. A
  session cannot merge in either state: GitHub refuses the merge to the
  sessions' App.
- **A reference to another repository's issue is qualified:** `owner/repo#N`
  or a full link. A bare `#N` links this repository's number, in a comment as
  in a body.
- **A value has one home, and everything else points to it.** A date, a
  window, a SHA or a count that one issue, record or document owns is written
  there. An issue's or pull request's body, and a Trigger on the
  [estate board](https://github.com/orgs/catincloud-labs/projects/1), point to
  it instead of copying it: *see #N for the date*, or the rule that derives
  the value (*the day after the window #N sets ends*), with only the context
  that goes beyond who, what, when, where and why. A Trigger keeps the time
  form and the Trigger date the board's README requires; the rest of its text
  points. A dated reading of the world or of a commit, such as a measurement,
  a hash, a command's output, or a return's merge commit and its `mergedAt`,
  is evidence of its day and stays; a dated reading of a value another record
  owns is a copy. A copy is replaced by a pointer, never re-dated. Copies
  already standing are not swept for: one is replaced when a change touches
  its sentence, and the rest stand until their items close and leave the
  board.
- **A claim a session posted on an issue, wrong when it was posted, is
  corrected by a follow-up comment** that cites the comment it corrects, not by
  editing it. A draft pull request's body is edited freely, with no note;
  once it has left draft, its body may be corrected in place,
  with a visible dated note saying what changed.
- **A ruling given in a session becomes a record once it is a comment on the
  issue it decides,** carrying the owner's words and posted before the pull
  request that cites it.
- **Read the thread before posting to it.** Re-fetch an issue's comments
  immediately before posting a proposal, a ruling or a question there, and read
  every one since your last read. Quote a comment you cite by its id, not a
  summary of it.
- **A return to another repository's issue carries the merge commit and its
  `mergedAt`.**
- **A branch with a pull request is brought up to `main` by merging `main`
  into it,** never by a rebase or a force-push: its body, its review and its
  comments cite its commits. In a public repository too: the squash takes the
  branch's tree, and its pull ref keeps the commits they cite.
- **A session cleans up what it made once the work that needed it has
  ended:** its pull request merged or closed, or, for work with no pull
  request, its record posted, not the issue's close. Where that session has
  ended, the session that started that session does this; what neither can
  reach is listed for the owner on the task's issue and never removed. In
  any clone, one outside the organisation included, these need no further
  word:
  - a worktree it made, once `git status --porcelain --ignored` shows only
    caches a tool rebuilds (virtual environments, test and lint caches, build
    output), `git stash list` shows no entry made on its branch, and its head
    is on `origin/main` or equals its merged pull request's head; any other
    ignored file is copied out first unless a durable copy holds it.
    Unlocked if locked, it goes by `git -C <clone> worktree remove <path>`,
    run from outside it, then `git -C <clone> worktree prune`;
  - then a local branch that no worktree has checked out, read with
    `git worktree list --porcelain`, whose tip is on `origin/main` or equals
    a merged or closed pull request's head, read with
    `git ls-remote origin refs/pull/<n>/head` since a squash leaves no tip on
    `main`, by `git update-ref -d refs/heads/<branch> <tip>`, which deletes
    it only at that tip;
  - a branch a merged pull request carried that the merge left on the
    organisation's remote, its tip equal to the pull request's head as
    `git ls-remote origin refs/heads/<branch>` reads it after the merge and
    again just before, since the push checks no tip, by
    `git push origin --delete <branch>`; never one the repository keeps for
    its own use;
  - its own scratch folder, and a staging folder it made once the hand-off's
    act is recorded done.
- **Everything else needs the owner's word:** any act on a remote outside the
  organisation; a remote branch of a pull request closed unmerged, which its
  deletion keeps from reopening, or of none; anything the session did not
  make or another session uses; and any `--force`. A clone outside the
  organisation does not load this file, so a brief for work there carries
  these bullets.
- **A worktree a session adds with `git worktree add` is locked while in
  use,** by `git worktree lock --reason <owner>/<repo>#<n>` naming its task,
  since nothing else marks it live: `git worktree remove`, even with one
  `--force`, refuses it. A session unlocks its own, or, once that session has
  ended, one whose reason names a task it started; any other lock stays and
  is listed for the owner.
- **Copy first, re-read, then remove by literal path.** What only the thing or
  the session holds, such as notes, drafts or a last message, is copied to a
  durable place before the removal or before the session ends. The state is
  re-read just before the removal, and the command names the path itself,
  never a variable or a wildcard. On any doubt or refusal, nothing is forced:
  the owner gets the exact command.

## This repository is ASCII

**No em-dashes. No decorative emoji. Anywhere in tracked files.** Guarded by
`tests/test_ascii_only.py`, which runs in the control step and checks every file
`git ls-files` reports, so it holds for files nobody has written yet.

Use `-` for an em-dash, or restructure: a colon, a comma, or parentheses usually
say it better. Use `=>` for an arrow and `...` for an ellipsis.

Two reasons, and they fail differently:

- **Encoding, observed rather than predicted.** The package summary once carried
  an em-dash. The metadata was valid UTF-8 and PyPI's web page rendered it, but
  `pip show` on a Windows console at cp1252 printed a replacement character.
  Metadata, exception messages and CLI output are read in terminals whose
  encoding nobody controls.
- **Register.** This repository is public. Em-dashes and severity emoji are a
  recognisable machine-written signature, and a package asking to be adopted
  should not read like one.

The private repositories in this estate keep their emoji taxonomy, deliberately.
A red circle meaning "this will bite you" is real signal for a reader who knows
the convention, and that convention does not travel to strangers. **The rule is
scoped to what is published, not to how the estate writes.**

**No exemption, since 2026-09-07.** `scripts/check_verification_section.py` was
  exempt until then: a vendored copy compared **byte-for-byte** against
  `workbench` by CI, so reformatting it here would have traded a passing test
  for a failing pipeline. The closing-keyword guard and its self-test were
  exempt on the same argument until 2026-09-04. Each ended when its source was
  scrubbed to ASCII and re-vendored (#77, then #85), and the skip set in the
  test left with the last entry rather than staying empty: a byte copy is fixed
  at its source, so a non-ASCII byte arriving in a re-vendor is a defect at the
  source, and this test is the first to see it. An entry in that set could
  never again be the right fix, which is why there is no set.

## The owner's workstation

This repository is authored on the owner's Windows workstation, with Git Bash
and Windows PowerShell 5.1 side by side. Each trap below was read there on
2026-10-12 and has been paid for at least once; re-read one before relying on
it.

- **A command handed to the owner runs in either shell.** One command per block;
  paths as `C:/...`; no `&&`, `||`, `;` chains, `$VAR`, `$(...)`, heredocs,
  `2>/dev/null`, line continuations or placeholders: a missing value is printed
  by a command handed over first. A command needing Git Bash says so on the line
  above it or comes with its PowerShell twin. A Windows command with `/flag`
  arguments (`schtasks`, `reg`) is marked as PowerShell. A `gh` command names
  `--repo <owner>/<repo>`, and an `ssh` command reaches one host.
- **Never run `python -`,** which reads its program from standard input: here it
  can hang until killed, even on an empty heredoc or `</dev/null`, or end
  silently having done nothing, and a script fed to it is decoded as cp1252. A
  Claude Code hook on the workstation refuses its plain spellings, interpreter
  options before the `-` included (`python -I -`, `python -X utf8 -`), and
  misses others, such as `bash -c 'python -'` or a `-` on a continued line.
  Write a script, a commit message or a pull request body to a file and use it
  by path (`python <file>`, `git commit -F <file>`,
  `gh pr create --body-file <file>`). A heredoc through an agent's shell can
  halve backslashes, so text holding one goes through a file too.
- **Git Bash rewrites path-shaped arguments.** Set `MSYS_NO_PATHCONV=1` on the
  one command that passes a `rev:path`, a `/`-leading pattern or a `/flag`.
  Never export it: it breaks `/c/...` paths for the rest of the shell. A
  rewritten argument fails quietly and can give an empty answer that looks real.
- **Git Bash `grep` cannot see a carriage return,** so its CR count is wrong
  either way. Check line endings with `git ls-files --eol` or a byte count in
  Python, and have Python write LF explicitly: bytes, or `newline` set to a line
  feed.
- **`jq` is not installed** (read 2026-10-13: `jq --version` prints an error in
  either shell, where `python --version` prints a version; `command -v jq` is no
  check in PowerShell, which runs it as `Get-Command -Verb jq` and prints
  nothing whether or not the tool exists). `gh --jq` works, built into `gh`;
  filter with it, `grep` or Python.
- **Python's default encoding here is cp1252,** so Python that prints
  non-ASCII runs as `python -X utf8`. A PowerShell 5.1 `Get-Content` and
  `Set-Content` round trip turns LF into CRLF, and mangles UTF-8 once either
  side names an encoding: never round-trip a tracked file through it.
- **A secret is compared by hash, never by diff:** a masked diff can print the
  whole value. Fetch a secret to a file, never to the terminal.
- **An agent's permission layer may refuse an act** (a secret read, an `ssh`, a
  merge, a scheduled task). Do not retry it in another form: hand the owner the
  exact command, one per block, and read the result back.

## Tests merged to main

This section is kept byte-identical in every repository that carries it.

A test case stays merged on `main` only when it is one of four kinds. Every
other case is an edge case: it is run on its branch and recorded there, and it
is not merged. Whether a kind applies is read. Whether another kept case
already covers a case is decided by planted defects, never by reading. A
control's arms and a contract's stated refusals are counted by clause.

- **The kinds kept.** Every kind that applies is recorded; only the verdict
  decides keeping.
  - A **contract**: an interface something else calls, including data
    contracts and a case asserting that two tracked files agree. *Something
    else* is another repository, an outside tool or service the tree calls or
    parses, an operator's command, configuration another repository writes, or
    a tracked document that relies on it. An interface nothing calls is not a
    contract.
  - **Governance**: who may act, spend, approve or provision, and whether an
    act happens: a dry run, a confirmation or an acknowledgement that withholds
    a write, a spend or a provision.
  - **Provenance**: where something came from.
  - **Calibration**: a control's own arms, shown to fire on a planted defect
    and to stay quiet on a clean case.
- **A case that runs no code of the tree,** only a dependency's or an outside
  tool's own behaviour, is governed by this bullet and not by *something else*
  above. It is a contract only where one of these, other than the test, names
  or carries the reliance: the code that branches on the behaviour, the
  repository's contract document, or the repository's agent rules. One case is
  kept per relied-on behaviour. A case pinning a known defect stays while a
  tracked document other than the test states the measured shape.
- **A check of the test's own helper, fake, fixture or harness** stays only
  where the kept case it serves would pass vacuously without it, and it follows
  that case. A test comparing its own constants or fixtures is not a case
  asserting that two tracked files agree.
- **Counted by clause.** A clause is cut as the governing text cuts it: one
  condition the text states is one clause, such as one side of a range, one
  forbidden character class, one spelling an outside grammar honours. A case
  fires a clause when its input meets that clause's condition. Keep one firing
  case per clause, and one quiet case per place the rule is enforced. The
  place is where the code enforcing the rule lives; a second call site of that
  code is not a second place.
  - One case may fill several clauses' slots, or a place's one quiet case,
    when a planted deletion of each clause's branch turns it red. Where
    clauses share one branch, each clause still keeps a case that fires it.
  - A case exactly at a bound stays only when a named dependent relies on the
    bound being inclusive.
  - An empty-input case stays only for a control that must fire on an empty
    set. A case asserting that empty input passes by design is a quiet case.
  - A further case stays only when it reaches a different code path, a branch
    whose deletion, or another plant that counts under *Plants decide
    coverage*, no other kept case would notice, or when it holds a type a
    contracted schema in the tree declares.
  - Plants compare a clause's firing cases only within that clause: a clause
    keeps a case that fires it even when the plant that turns that case red
    also turns another clause's case red.
  - An arm recorded once against a planted defect, written down where it ran,
    needs no case on `main`.
- **Plants decide coverage.** Whether another kept case notices a case, and
  which cases for a clause or a place are equal, are decided by running
  plants, not by reading. This applies only to a case of a kind kept; a case
  of none is an edge case without plants. A clause's only firing case and a
  place's only quiet case raise neither question, and are sorted by reading.
  Where a clause has more than one firing case, or a place more than one
  quiet case, a reader without plant results marks each of them *plant-owed*
  and does not sort it. The rest of this bullet is applied only by a sort
  that holds plant results.
  - The plants are one deletion per branch of the code that enforces the
    clause, and a flip of the clause's own value where the clause is a value.
    A case reached only by a branch no plant covered stays.
  - A plant counts when it is a deletion, a flip of the clause's own value, or
    a defect the governing text or a record names: the clause's own named
    failure, such as an inclusive bound made exclusive, or a defect that
    reached `main`, cited where it was found. No other plant counts. A case
    that only a plant that does not count separates is undecidable, and it
    stays.
  - A plant that stops at its time cap is not noticed by any case: it cannot
    move a case, and the cases it touched stay.
  - A deterministic crash counts as noticed: a run of the kept cases that goes
    red by a crash has noticed the deletion.
- **A refusal a contract states** keeps one firing case per stated clause,
  when removing its enforcement changes what a caller sees. Stating the limit
  in a document is not enough. A stated status that no reachable path raises
  is an edge case until a path reaches it.
- **A caller includes a named reader of the output:** an alert rule, a runbook
  query, a readout, a sensor, or a document that relies on it. A CI check is
  a named reader only when it reads the output in the same pipeline, with no
  person in between; an output a person pastes into a document is read
  through the document, not by the check that reads the document. Where none
  is named, a reader is warranted by default only when the output is the only
  production evidence of a governance refusal, a provenance record or spend.
  *Spend* is money a call bills: a line reporting API points or quota is not,
  for that reason, production evidence of spend. The owner can override that
  default for a kind of output. Where a warranted reader is missing, the case
  is kept and the reader is owed; in a sweep, it is added in that repository's
  sweep pull request. Where none is warranted, the case is an edge case.
  This is judged once per kind of output, by event or field name, not per
  case.
- **A regression case** stays only when its defect reached `main`, meaning a
  commit on `main` held it, and the case protects one of the four kinds. It
  cites where the defect was found. A case labelled a regression that cites no
  commit is sorted like any other case. A regression label never removes a
  case that is a clause's firing case.
- **The unit** is the case as its runner reports it: a pytest node id with its
  parameter id, a terraform `run` block, a dbt test, or one `expect(` or
  `check(` call. The rule binds any file or `--self-test` mode whose job is to
  run cases against the tree, wherever it sits. *Not merged* means the tree. A
  check that asks one question for a person is a reading, not a test, and is
  removed once answered. A fixture follows its cases, and one that no kept
  case uses is removed in the same change.
- **Which case represents a group.** Plants decide which cases are equal.
  Among unequal cases for one clause, the one whose planted deletions cover
  the most of the clause's branches stays. Among equal ones, the author of the
  change chooses the one another document cites by name, otherwise the one in
  the defect's shape, otherwise the first in the file, and review checks the
  count, not that choice.
- **Where cases run.** Kept cases run in CI on every pull request. Edge cases
  run on the branch. A control's arm may instead be run once against a planted
  defect and recorded where it ran. Nothing is assigned to a continuous place
  yet.
- **An edge case is recorded** by committing it on the branch and removing it
  by a later commit before the merge. The pull request body names the commit
  that held it, the command, and the outcome at that commit, so anyone can
  re-run it with `git show <commit>:<path>`.
- **A kept case's plants are recorded** in the body of the pull request
  that adds or changes it: the commit the plants ran against, the
  command, and each plant with the kept cases that noticed it. A case
  that raised no coverage question, a clause's only firing case or a
  place's only quiet case, is marked so instead.
- **The words.** A *control* is a check shown to fire on a planted defect and to
  stay quiet on a clean case. A *guard* is a control that refuses.
  *Validation* is a check run against the running estate.
- **What checks this is review,** until ruled otherwise.

## Conventions

- Line endings are LF everywhere, enforced by `.gitattributes`.
- Every source file carries `# Copyright 2026 David Anaya` and
  `# SPDX-License-Identifier: Apache-2.0`.
- Markdown is linted in CI with a shared config. Two rules are off deliberately:
  `MD013` (line length) and `MD041` (first line must be a top-level heading) -
  `MD041` because the GitHub templates under `.github/` correctly do not start
  with an H1.
  - **`MD024` collided with a changelog until 2026-08-27, when the estate
    default paid it at the source.** `siblings_only` is now set in the shared
    config and in this vendored copy, so a second release section carrying
    `### Added` lints clean while the same heading twice under ONE parent
    still fires. The fix deliberately did not go through a local root
    `.markdownlint.json`: a local file **outranks** the shared one entirely,
    so it would have had to restate `MD013` and `MD041` too - two copies of a
    decision, which is why this sat as a known cost instead. Historical
    changelog sections keep their bold lead-ins (history does not change);
    new entries may use real sub-headings again.
- **Never put a number in a document that something else can change.** A test
  count, an export count, a timing - cite the command instead.

## Registries

How this repository keeps its registries. Each rule below was ruled on #249
and links to its ruling, which holds the reasoning; nothing here restates it.
The builds the rulings owe are sub-issues of #249, and some have not landed.

### What a registry is

Ruled by [decision 1](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7529752072)
[rulings 1.1 to 1.4](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7529866516)
and [rulings 1.5 and 1.6](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7571535803).
What the census below prints is sorted by it ([ruling 8.3](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7535743083)).

- **A registry is a list, a value or a table, kept by hand, that states a fact
  about the package, its tree, or an interface it depends on.** That includes
  another tool's vocabulary copied here, and a single value a user sees or
  writes.
  - Facts stated in a file whose format a consumer sets (`pyproject.toml`, the
    workflows, `.github/allowed_signers`, `.github/CODEOWNERS`,
    `.github/dependabot.yml`) are registries. Those files keep the format
    their consumers set, and nothing is moved out of them for its format's
    sake (1.1).
  - A set of values a check requires the tree's files to use is a vocabulary
    of the tree, and a registry (1.2).
  - A name one file sets and another reads, such as an environment variable,
    is a registry held as copies (1.3). So is a lookup keyed by a name
    another file defines, such as `_DETAIL` in `scripts/file_upstream_red.py`,
    keyed by a test's name (1.5).
  - `LICENSE` and the `license` field of `pyproject.toml` are two statements
    of one fact, a copy (1.6).
- **What does not count, and what governs it instead:** a check's own
  recognition rules and filing conventions, by that check's calibration, or,
  where its row in *Where each guard's red arm lives*
  (`docs/design/verification.md`) says so, by failing closed (1.4);
  dataclass defaults and enum members, by the type check, the coding standard
  and semantic versioning; test inputs, fixtures, accumulators and stand-ins,
  by *Tests merged to main*; and dated measurements, by the dated-reading
  rule. A check's filing convention, such as `UPSTREAM` in
  `scripts/file_upstream_red.py`, is one of the first (1.5). The per-file
  `SPDX-License-Identifier` headers are not registries: each is its file's
  own declaration, in SPDX's format (1.6).
- **Whom the registries serve first:** end users, in this order: someone
  using the package on their own Dagster project, then someone choosing an
  engine release, then someone implementing a format. Contributors and
  maintainers come second.

### Where a registry lives: the form follows the reader

Ruled by [decision 2](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534151913),
[rulings 2.4 to 2.6](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534261420)
[rulings 2.7 to 2.9](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534334428)
and [ruling 2.10](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7571535803).

- **A registry the package's own code reads stays a Python constant in
  `src/`.**
- **A registry an end user meets and the package's own code does not read,
  other than a table in the document that explains it or a document's own
  header, moves into a YAML file in `registries/`,** at the top of the tree,
  one file per subject. Tests may read it.
- **A registry only contributors and maintainers meet stays as it is:** a
  Python constant beside the test or script that reads it, or a Markdown
  table. A constant in an example stays in the example that reads it (2.6).
- **No registry file ships in the wheel or the sdist.**
- **A statement of a fact whose home is elsewhere, in prose or in a table, is
  a copy** (2.8). It takes no form of its own, and is held as *Copies* below
  says. Elsewhere is anywhere but the home: a docstring a reader meets apart
  from the constant is a copy even in the file that holds it, and a comment
  on the home's own lines is part of the home (2.10).

### How a registry reaches its readers

Ruled by [decision 3](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534446033)
and [rulings 3.5 and 3.6](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534507755).

- **By a link to its home, or by a table a test holds equal to its home. No
  table is generated.**
- A link from `README.md` into `registries/` names `main`, not a release
  (3.6). The link check in `tests/test_design_docs.py` reads `README.md` too,
  and reads its absolute links into `blob/main/` and `tree/main/` as paths in
  the tree (3.5, #261).

### A registry file's shape

Ruled by [decision 4](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534627375).

- **The test that loads a registry file checks its shape with plain
  assertions:** the fields each entry must carry, their types, and no field
  the reader does not know, so a misspelled field name is refused. The
  expected fields live in the test.
- **The loader refuses a repeated key,** wherever it appears in a registry
  file, and every test that reads a registry file uses that loader.

### Compared with its source

Ruled by [decision 5](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534739194)
and [ruling 5.5](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534790554).

- **Each hand-declared list is compared with its source by a test in a step
  that can read the source, in every direction in which a wrong entry would go
  unseen.** A direction in which the code fails closed counts as governed.
- **Where no step can read the source, the registry says who reads it,
  against what, and when.**
- In a table in a document, a row that names something a program can list (a
  job, a workflow, a class, a symbol) is compared both ways with what its
  document's `Describes` names; a cell in prose is read by a person in the
  change that touches the row's subject (5.4, 5.5).
- dbt's spelling is compared under #250, not under this section (5.1).

### A field that classifies

Ruled by [decision 6](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534844452).

- **A field that classifies takes a fixed set of values that a test
  enforces.** The set has one home, the test; another statement of it is a
  copy. In a file in `registries/`, the set is held in that file's shape check
  (6.3).

### Copies

Ruled by [decision 7](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534934487)
[rulings 7.13 to 7.16](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7535743083)
and [ruling 7.17](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7571535803).

- **Each registry has one home, and each other statement of it is held equal
  to the home by a test, kept independent on purpose with a comment beside it
  saying why, or removed in favour of reading the home.**
- **A value that moves, such as a version or a pin, is held by counting where
  it appears,** as `EXPECTED` in `tests/test_pin_coherence.py` does, not by a
  test that writes it down again. Each pin so counted is also held to one
  version across its sites (7.13).
- **A count written as a word in prose is reworded when a change touches its
  sentence,** to name the set without its size, under *Conventions*' rule
  against a number something else can change. A change that rewrites a
  sentence for another reason rewords its count with it. Until then it does
  not make its registry one that does neither, and no change sweeps for them
  (7.16, 7.17). The counts rulings 7.5 and 7.16 name were reworded by their
  own builds.

### The census

Ruled by [ruling 8.2](https://github.com/catincloud-labs/dagster-dex/issues/249#issuecomment-7534978599).

```bash
python scripts/registry_census.py
```

**The author of a change that adds, moves or copies a registry runs it and
quotes what it prints in the pull request.** It prints candidates, each read a
superset, and which of them are registries is the author's reading, by *What a
registry is* above. It reads the files git tracks, writes nothing, and ends
every run with what it does not see. It
keeps no list of where each registry lives, and nothing fails on a registry it
finds unplaced: ruling 8.2 did not take that test.
