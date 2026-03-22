# compact-eval

Compaction quality analyzer for Claude Code transcripts. Measures what survives conversation compaction by comparing ground truth (files modified, git commits, human messages, corrections) against compaction summaries.

## Quick Start

```bash
uv tool install git+https://github.com/benthomasson/compact-eval
compact-eval scan                    # find all sessions with compactions
compact-eval report <path.jsonl>     # full coverage report
```

## Development

```bash
git clone https://github.com/benthomasson/compact-eval
cd compact-eval
uv tool install -e .
```

Or run directly:

```bash
./compact-eval scan
```

## Subcommands

### `scan [--dir <path>]`
Scan `~/.claude/projects/` for all JSONL files with compact boundaries. Lists sessions with compaction count, trigger type, token counts.

### `extract <jsonl>`
Parse JSONL, split at compact boundaries, extract ground truth from each segment: files touched, commits, human messages, corrections, tool usage.

### `compare <jsonl>`
For each compaction: extract cumulative ground truth from all prior segments, check coverage in the summary. One-line-per-compaction output.

### `report <jsonl> [--json]`
Full report with per-segment and session-level coverage metrics. Default human-readable; `--json` for programmatic output.

## How It Works

Claude Code transcripts are JSONL files where each line is a record (user message, assistant response, tool use, system event). Compaction events appear as `compact_boundary` records followed by a summary message.

**Ground truth extraction:** For each segment between compactions, extract what actually happened — files written/edited, git commits made, human messages typed, corrections issued.

**Coverage checking:** Compare the cumulative ground truth against each compaction summary using substring matching (files, commits) and keyword coverage (messages, corrections).

**Metrics:**
- File coverage: did the summary mention modified files?
- Commit coverage: did the summary mention commit messages?
- Message coverage: did the summary preserve the gist of human messages?
- Correction coverage: did the summary preserve human corrections? (highest priority)
