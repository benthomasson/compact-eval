"""JSONL parsing, segment splitting, and ground truth extraction."""

import json
import os
import re
from pathlib import Path

from . import FileAction, GitCommit, HumanMessage, SegmentGroundTruth

# Correction patterns — human messages matching these indicate a correction
CORRECTION_PATTERNS = [
    r"\bwait\b", r"\bno,", r"\bwrong\b", r"\bfix\s", r"\bactually\b",
    r"\bwhy did you\b", r"\bdon'?t\b", r"\bthat'?s not\b", r"\bI said\b",
    r"\binstead\b",
]
CORRECTION_RE = re.compile("|".join(CORRECTION_PATTERNS), re.IGNORECASE)

# Stop words for keyword extraction
STOP_WORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "through", "during",
    "before", "after", "above", "below", "between", "out", "off", "over",
    "under", "again", "further", "then", "once", "and", "but", "or", "nor",
    "not", "so", "yet", "both", "each", "few", "more", "most", "other",
    "some", "such", "no", "only", "own", "same", "than", "too", "very",
    "just", "because", "if", "when", "while", "about", "up", "that",
    "this", "these", "those", "it", "its", "i", "you", "he", "she", "we",
    "they", "me", "him", "her", "us", "them", "my", "your", "his",
    "our", "their", "what", "which", "who", "whom", "how", "where",
    "there", "here", "all", "any", "also", "let", "please", "thanks",
    "thank", "yes", "yeah", "ok", "okay", "sure", "right", "like",
})


def parse_jsonl(path: str | Path) -> list[dict]:
    """Parse a JSONL file into a list of records."""
    records = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def is_compact_boundary(record: dict) -> bool:
    return record.get("type") == "system" and record.get("subtype") == "compact_boundary"


def is_compact_summary(record: dict) -> bool:
    return record.get("type") == "user" and record.get("isCompactSummary") is True


def is_human_message(record: dict) -> bool:
    """True for user-typed messages (string content), not tool results or system artifacts."""
    if record.get("type") != "user":
        return False
    if record.get("isCompactSummary"):
        return False
    content = record.get("message", {}).get("content", "")
    if not isinstance(content, str):
        return False
    # Filter system artifacts that appear as user messages
    if content.startswith("<local-command-"):
        return False
    if content.startswith("Unknown skill:"):
        return False
    return True


def is_assistant_message(record: dict) -> bool:
    return record.get("type") == "assistant"


def get_timestamp(record: dict) -> str:
    return record.get("timestamp", "")


def get_user_text(record: dict) -> str:
    """Extract text content from a user record."""
    msg = record.get("message", {})
    content = msg.get("content", "")
    if isinstance(content, str):
        return content
    # Array of content blocks — extract text from tool_result blocks
    parts = []
    for block in content:
        if isinstance(block, dict):
            if block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif block.get("type") == "tool_result":
                # Tool results may have string or array content
                tc = block.get("content", "")
                if isinstance(tc, str):
                    parts.append(tc)
                elif isinstance(tc, list):
                    for tb in tc:
                        if isinstance(tb, dict) and tb.get("type") == "text":
                            parts.append(tb.get("text", ""))
    return "\n".join(parts)


def extract_tool_uses(record: dict) -> list[dict]:
    """Extract tool_use blocks from an assistant record."""
    msg = record.get("message", {})
    content = msg.get("content", [])
    if not isinstance(content, list):
        return []
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]


def extract_files_modified(tool_uses: list[dict]) -> list[FileAction]:
    """Extract file write/edit actions from tool uses."""
    files = []
    seen = set()
    for tu in tool_uses:
        name = tu.get("name", "")
        inp = tu.get("input", {})
        if name in ("Write", "Edit"):
            path = inp.get("file_path", "")
            if path:
                key = (path, name.lower())
                if key not in seen:
                    seen.add(key)
                    files.append(FileAction(path=path, action=name.lower()))
    return files


def extract_git_commits(tool_uses: list[dict]) -> list[GitCommit]:
    """Extract git commit messages from Bash tool uses."""
    commits = []
    for tu in tool_uses:
        if tu.get("name") != "Bash":
            continue
        cmd = tu.get("input", {}).get("command", "")
        if "git commit" not in cmd:
            continue
        msg = _extract_commit_message(cmd)
        if msg:
            commits.append(GitCommit(message=msg, timestamp=""))
    return commits


def _extract_commit_message(cmd: str) -> str:
    """Extract commit message from a git commit command string."""
    # Pattern 1: heredoc — git commit -m "$(cat <<'EOF'\n...\nEOF\n)"
    heredoc = re.search(
        r"git\s+commit\s+.*?-m\s+\"\$\(cat\s+<<'?EOF'?\s*\n(.*?)\nEOF",
        cmd, re.DOTALL
    )
    if heredoc:
        return heredoc.group(1).strip()

    # Pattern 2: double-quoted — git commit -m "..."
    dq = re.search(r'git\s+commit\s+.*?-m\s+"([^"]*)"', cmd)
    if dq:
        return dq.group(1).strip()

    # Pattern 3: single-quoted — git commit -m '...'
    sq = re.search(r"git\s+commit\s+.*?-m\s+'([^']*)'", cmd)
    if sq:
        return sq.group(1).strip()

    return ""


def is_meaningful_message(text: str) -> bool:
    """Check if a message is meaningful (not too short after stop word removal)."""
    words = re.findall(r'\w+', text.lower())
    meaningful = [w for w in words if w not in STOP_WORDS and len(w) >= 3]
    return len(meaningful) >= 3


def is_correction(text: str) -> bool:
    """Check if a message matches correction patterns."""
    return bool(CORRECTION_RE.search(text))


def split_segments(records: list[dict]) -> tuple[list[list[dict]], list[dict], list[dict]]:
    """Split records into segments at compact boundaries.

    Returns:
        segments: list of record lists (one per segment)
        boundaries: list of compact_boundary records
        summaries: list of summary records (one per boundary)
    """
    segments = []
    boundaries = []
    summaries = []
    current_segment = []

    for record in records:
        if is_compact_boundary(record):
            segments.append(current_segment)
            boundaries.append(record)
            current_segment = []
        elif is_compact_summary(record):
            summaries.append(record)
            # Don't add summary to the new segment — it's metadata
        else:
            current_segment.append(record)

    # Final segment (after last boundary, or entire file if no boundaries)
    if current_segment:
        segments.append(current_segment)

    return segments, boundaries, summaries


def extract_ground_truth(segment: list[dict], segment_index: int) -> SegmentGroundTruth:
    """Extract ground truth from a single segment."""
    files_modified = []
    git_commits = []
    human_messages = []
    corrections = []
    tool_counts: dict[str, int] = {}
    timestamps = []

    for record in segment:
        ts = get_timestamp(record)
        if ts:
            timestamps.append(ts)

        if is_human_message(record):
            text = get_user_text(record)
            if text and is_meaningful_message(text):
                msg = HumanMessage(
                    text=text,
                    timestamp=ts,
                    is_correction=is_correction(text),
                )
                human_messages.append(msg)
                if msg.is_correction:
                    corrections.append(msg)

        elif is_assistant_message(record):
            tool_uses = extract_tool_uses(record)
            for tu in tool_uses:
                name = tu.get("name", "unknown")
                tool_counts[name] = tool_counts.get(name, 0) + 1

            files_modified.extend(extract_files_modified(tool_uses))
            for commit in extract_git_commits(tool_uses):
                commit.timestamp = ts
                git_commits.append(commit)

    # Deduplicate files (keep unique path+action pairs)
    seen_files = set()
    deduped_files = []
    for f in files_modified:
        key = (f.path, f.action)
        if key not in seen_files:
            seen_files.add(key)
            deduped_files.append(f)

    return SegmentGroundTruth(
        segment_index=segment_index,
        start_time=timestamps[0] if timestamps else "",
        end_time=timestamps[-1] if timestamps else "",
        files_modified=deduped_files,
        git_commits=git_commits,
        human_messages=human_messages,
        corrections=corrections,
        tool_counts=tool_counts,
    )


def extract_all(path: str | Path) -> tuple[list[SegmentGroundTruth], list[dict], list[dict]]:
    """Parse JSONL and extract ground truth for all segments.

    Returns:
        ground_truths: list of SegmentGroundTruth (one per segment)
        boundaries: list of compact_boundary records
        summaries: list of summary records
    """
    records = parse_jsonl(path)
    segments, boundaries, summaries = split_segments(records)

    ground_truths = []
    for i, segment in enumerate(segments):
        gt = extract_ground_truth(segment, i)
        ground_truths.append(gt)

    return ground_truths, boundaries, summaries


def scan_projects(base_dir: str | Path | None = None) -> list[dict]:
    """Scan ~/.claude/projects/ for JSONL files with compact boundaries.

    Returns list of dicts with: path, project, session_id, compaction_count,
    auto_count, manual_count, token_counts
    """
    if base_dir is None:
        base_dir = Path.home() / ".claude" / "projects"
    else:
        base_dir = Path(base_dir)

    results = []
    if not base_dir.exists():
        return results

    for project_dir in sorted(base_dir.iterdir()):
        if not project_dir.is_dir():
            continue
        for jsonl_file in sorted(project_dir.glob("*.jsonl")):
            info = _scan_single(jsonl_file, project_dir.name)
            if info and info["compaction_count"] > 0:
                results.append(info)

    return results


def _scan_single(path: Path, project_name: str) -> dict | None:
    """Scan a single JSONL for compaction metadata."""
    try:
        auto_count = 0
        manual_count = 0
        token_counts = []

        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                if is_compact_boundary(record):
                    meta = record.get("compactMetadata", {})
                    trigger = meta.get("trigger", "unknown")
                    if trigger == "auto":
                        auto_count += 1
                    else:
                        manual_count += 1
                    pre_tokens = meta.get("preTokens", 0)
                    if pre_tokens:
                        token_counts.append(pre_tokens)

        total = auto_count + manual_count
        if total == 0:
            return None

        return {
            "path": str(path),
            "project": project_name,
            "session_id": path.stem,
            "compaction_count": total,
            "auto_count": auto_count,
            "manual_count": manual_count,
            "token_counts": token_counts,
        }
    except (json.JSONDecodeError, OSError):
        return None
