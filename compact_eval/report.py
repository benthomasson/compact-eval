"""Report formatting — human-readable and JSON output."""

import json
from dataclasses import asdict
from pathlib import Path

from . import CompactionReport


def format_text_report(
    reports: list[CompactionReport],
    jsonl_path: str,
    project: str | None = None,
) -> str:
    """Format a human-readable report."""
    session_id = Path(jsonl_path).stem
    if project is None:
        project = Path(jsonl_path).parent.name

    auto_count = sum(1 for r in reports if r.trigger == "auto")
    manual_count = sum(1 for r in reports if r.trigger == "manual")

    lines = [
        f"Session: {session_id}",
        f"Project: {project}",
        f"Compactions: {len(reports)} ({auto_count} auto, {manual_count} manual)",
        "",
    ]

    for r in reports:
        gt = r.ground_truth
        n_files = len(gt.files_modified)
        n_commits = len(gt.git_commits)
        n_msgs = len(gt.human_messages)
        n_corr = len(gt.corrections)

        lines.append(f"=== Compaction {r.segment_index + 1} ({r.trigger}, {r.pre_tokens:,} tokens) ===")
        lines.append(f"Summary: {r.summary_length:,} chars")
        lines.append(
            f"Ground truth: {n_files} files modified, {n_commits} commits, "
            f"{n_msgs} messages, {n_corr} corrections"
        )
        lines.append("")

        # Coverage metrics
        cov_file = sum(1 for c in r.coverage if c.item_type == "file" and c.covered)
        cov_commit = sum(1 for c in r.coverage if c.item_type == "commit" and c.covered)
        cov_msg = sum(1 for c in r.coverage if c.item_type == "message" and c.covered)
        cov_corr = sum(1 for c in r.coverage if c.item_type == "correction" and c.covered)

        if n_files:
            lines.append(f"  Files modified:  {cov_file:>3}/{n_files:<3} ({r.file_coverage_pct:.1f}%)")
        if n_commits:
            lines.append(f"  Git commits:     {cov_commit:>3}/{n_commits:<3} ({r.commit_coverage_pct:.1f}%)")
        if n_msgs:
            lines.append(f"  Human messages:  {cov_msg:>3}/{n_msgs:<3} ({r.message_coverage_pct:.1f}%)")
        if n_corr:
            lines.append(f"  Corrections:     {cov_corr:>3}/{n_corr:<3} ({r.correction_coverage_pct:.1f}%)")

        # Dropped items
        dropped = [c for c in r.coverage if not c.covered]
        if dropped:
            lines.append("")
            lines.append("  DROPPED:")
            for d in dropped:
                label = d.item_type.upper()
                if d.confidence > 0:
                    lines.append(f"    {label:11s} {d.item_text} (confidence: {d.confidence:.2f})")
                else:
                    lines.append(f"    {label:11s} {d.item_text}")

        lines.append("")

    # Session summary
    if reports:
        lines.append("=== Session Summary ===")
        avg_file = _avg([r.file_coverage_pct for r in reports])
        avg_commit = _avg([r.commit_coverage_pct for r in reports])
        avg_msg = _avg([r.message_coverage_pct for r in reports])
        avg_corr = _avg([r.correction_coverage_pct for r in reports])
        lines.append(f"Avg file coverage:       {avg_file:.1f}%")
        lines.append(f"Avg commit coverage:     {avg_commit:.1f}%")
        lines.append(f"Avg message coverage:    {avg_msg:.1f}%")
        lines.append(f"Avg correction coverage: {avg_corr:.1f}%")

    return "\n".join(lines)


def format_json_report(reports: list[CompactionReport]) -> str:
    """Format reports as JSON."""
    data = []
    for r in reports:
        d = asdict(r)
        data.append(d)
    return json.dumps(data, indent=2, default=str)


def format_scan_results(results: list[dict]) -> str:
    """Format scan results as a table."""
    if not results:
        return "No compactions found."

    lines = [
        f"{'Project':<50s} {'Session':<38s} {'Total':>5s} {'Auto':>4s} {'Man':>4s} {'Avg Tokens':>10s}",
        "-" * 115,
    ]

    total_compactions = 0
    for r in results:
        avg_tokens = (
            sum(r["token_counts"]) // len(r["token_counts"])
            if r["token_counts"] else 0
        )
        lines.append(
            f"{r['project']:<50s} {r['session_id'][:36]:<38s} "
            f"{r['compaction_count']:>5d} {r['auto_count']:>4d} "
            f"{r['manual_count']:>4d} {avg_tokens:>10,d}"
        )
        total_compactions += r["compaction_count"]

    lines.append("-" * 115)
    lines.append(
        f"Total: {len(results)} sessions, {total_compactions} compactions "
        f"across {len(set(r['project'] for r in results))} projects"
    )

    return "\n".join(lines)


def format_extract_results(
    ground_truths: list,
    boundaries: list[dict],
) -> str:
    """Format extraction results showing ground truth per segment."""
    lines = []
    for i, gt in enumerate(ground_truths):
        is_last = i == len(ground_truths) - 1
        header = f"=== Segment {i} ==="
        if i < len(boundaries):
            meta = boundaries[i].get("compactMetadata", {})
            header += f" (followed by {meta.get('trigger', '?')} compaction, {meta.get('preTokens', 0):,} tokens)"
        elif is_last:
            header += " (final, no compaction)"
        lines.append(header)
        lines.append(f"Time: {gt.start_time} — {gt.end_time}")
        lines.append("")

        if gt.files_modified:
            lines.append(f"  Files modified ({len(gt.files_modified)}):")
            for f in gt.files_modified:
                lines.append(f"    [{f.action}] {f.path}")

        if gt.git_commits:
            lines.append(f"  Git commits ({len(gt.git_commits)}):")
            for c in gt.git_commits:
                first_line = c.message.split("\n")[0][:80]
                lines.append(f"    {first_line}")

        if gt.human_messages:
            lines.append(f"  Human messages ({len(gt.human_messages)}):")
            for m in gt.human_messages:
                tag = " [CORRECTION]" if m.is_correction else ""
                text = m.text.replace("\n", " ")[:80]
                lines.append(f"    {text}{tag}")

        if gt.tool_counts:
            lines.append(f"  Tool usage:")
            for tool, count in sorted(gt.tool_counts.items(), key=lambda x: -x[1]):
                lines.append(f"    {tool}: {count}")

        lines.append("")

    return "\n".join(lines)


def _avg(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)
