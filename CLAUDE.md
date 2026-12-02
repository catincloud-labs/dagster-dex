# CLAUDE.md

The operating rules for this repository are in `AGENTS.md`. By default,
Claude Code reads an `AGENTS.md` by itself only while no `CLAUDE.md`,
`.claude/CLAUDE.md` or `CLAUDE.local.md` sits in the working directory or any
directory above it, other than the user's own `~/.claude/CLAUDE.md`, and some
sessions cannot read one at all. Without this file, one such file anywhere on
that path, even an uncommitted `CLAUDE.local.md` or a `CLAUDE.md` outside the
repository, would stop Claude Code reading the rules for every session started
at or below it. With it, the rules arrive through the import below, so a
session started here gets them whatever else sits on the path. Read 2026-12-02 in Claude Code's
[memory documentation](https://code.claude.com/docs/en/memory).

The line below is an import, not a citation. `AGENTS.md` stays the single
source; this file must never grow a second copy of anything in it, because two
copies of a rule is one rule and one stale claim.

@AGENTS.md

The import above loads only when a session starts in this directory. If your working directory is below it, read `AGENTS.md` beside this file before you act.
