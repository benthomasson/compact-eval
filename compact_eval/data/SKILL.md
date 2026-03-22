---
name: compact-eval
description: Analyze compaction quality in Claude Code transcripts — measure what survives compaction
argument-hint: "[scan|extract|compare|report] [args...]"
allowed-tools: Bash(compact-eval *), Bash(./compact-eval *), Read, Grep, Glob
---

You are analyzing compaction quality using the `compact-eval` CLI tool. It measures what ground truth (files modified, git commits, human messages, corrections) survives conversation compaction in Claude Code transcripts.

## How to Run

Try these in order until one works:
1. `compact-eval $ARGUMENTS` (if installed via uv/pip)
2. `./compact-eval $ARGUMENTS` (if in the repo directory)

## Subcommand Behavior

### `scan`
Run `compact-eval scan` to find all JSONL files with compactions in `~/.claude/projects/`. Use `--dir <path>` to scan a different directory.

### `extract`
Run `compact-eval extract <path.jsonl>` to see ground truth per segment: files modified, git commits, human messages, corrections, tool usage.

### `compare`
Run `compact-eval compare <path.jsonl>` for one-line-per-compaction coverage summary.

### `report`
Run `compact-eval report <path.jsonl>` for full human-readable report with dropped items. Use `--json` for programmatic output.

## After Any Command

- Highlight any corrections that were dropped (highest priority items)
- Note patterns: do later compactions lose more files? Do auto vs manual compactions differ?
- Keep responses concise — the tool output speaks for itself
