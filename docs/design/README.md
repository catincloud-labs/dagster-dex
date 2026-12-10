# Design documents

A document here describes how part of this package works today, and decides
nothing. Each decision it touches links to where the decision is made (the
top-level `README.md`, `AGENTS.md`, a module docstring, `CHANGELOG.md`), so a
rule has one home and a change to it is made there.

## The header

Three bullets come first after the title:

```markdown
- **Status:** living
- **Describes:** `src/dagster_dex/project.py`, `src/dagster_dex/dex.py`
- **Reviewed:** 2026-10-30 at `c4e8231`
```

- **Status** is `living`, `frozen` or `dead`, as the first word. A `living`
  document is kept true as the code moves. A `frozen` one is a record of a
  moment, and a `dead` one names what replaced it.
- **Describes** names, in backticks and from the repository root, the files
  the document is about. A change to one of them is the moment to re-read the
  document.
- **Reviewed** is the date and the commit the document was last checked
  against.

A bullet may run on to lines indented two spaces. A document states the
present. Where this repository keeps text a document no longer carries is
[`CHANGELOG.md`, *How this section read before*](../../CHANGELOG.md#how-this-section-read-before).

## What is checked

`tests/test_design_docs.py` reads every document in this directory except this
one. It requires the three bullets and a known Status, a date and a
commit-shaped sha on the Reviewed line, that every path on the Describes line
exists, that every backticked `dagster_dex.<module>.<name>` the document
mentions resolves to an attribute of that module, and that every relative
inline link reaches a file and, where it names one, a heading. It reads the
repository's own `README.md` the same way, where the links into the tree are
absolute because it is the package's page on PyPI: a link into
`https://github.com/catincloud-labs/dagster-dex/blob/main/` or `tree/main/` is
read as a path in the tree, and a link to any other site is not read. It
refuses reference-style links, and a link into the tree written as anything
but an inline link, rather than reading them.

It also holds each table that lists a set the code holds to that set, both
ways: the tier tables in the repository's `README.md` and `AGENTS.md` to the
protocols `tier_of` tests, the write tier's table and *The contracts and their
hooks* in `implementing-a-format.md` to the frozen dataclasses and the
contracts the package exports, and *Step 2* in `dagster-to-dex.md` to the
parsers. In `verification.md` it holds the jobs table to the jobs of the
workflows it names, apart from the ones it leaves out with a reason; each job
the axes table names to a job that exists; and each *Kind* cell of the guard
table to the kinds its lead-in defines. A *Tier* cell begins with a tier, and
the Status vocabulary above is the one the header check takes, as the labels
in the example and the bullets above are the ones it requires. Where the
engine is installed, each method the upstream column of `AGENTS.md`'s
protocol-names table names is one the protocol it names defines in
`exmergo_dex_core.adapters.project`.

It does not check that the Reviewed commit exists, and it cannot check that
the prose is true; re-reading against the code is what the Reviewed line
records.
