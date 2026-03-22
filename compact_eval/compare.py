"""Coverage checking — ground truth vs compaction summary."""

import os
import re

from . import (
    CoverageResult, CompactionReport, SegmentGroundTruth,
    FileAction, GitCommit, HumanMessage,
)
from .extract import STOP_WORDS


MESSAGE_COVERAGE_THRESHOLD = 0.4  # 40% keyword match = "covered"


def check_file_coverage(files: list[FileAction], summary: str) -> list[CoverageResult]:
    """Check if file paths appear in the summary."""
    results = []
    summary_lower = summary.lower()
    for f in files:
        basename = os.path.basename(f.path).lower()
        # Try basename first, then relative path fragments
        if basename in summary_lower:
            results.append(CoverageResult("file", f.path, True, 1.0))
        elif f.path.lower() in summary_lower:
            results.append(CoverageResult("file", f.path, True, 1.0))
        else:
            # Try path without home dir prefix
            short = f.path.replace(os.path.expanduser("~"), "~")
            if short.lower() in summary_lower:
                results.append(CoverageResult("file", f.path, True, 0.9))
            else:
                results.append(CoverageResult("file", f.path, False, 0.0))
    return results


def check_commit_coverage(commits: list[GitCommit], summary: str) -> list[CoverageResult]:
    """Check if commit messages appear in the summary."""
    results = []
    summary_lower = summary.lower()
    for c in commits:
        first_line = c.message.split("\n")[0].strip().lower()
        if not first_line:
            continue
        # Check if the first line (or a substantial substring) appears
        if first_line in summary_lower:
            results.append(CoverageResult("commit", c.message, True, 1.0))
        else:
            # Try keywords from commit message
            words = [w for w in re.findall(r'\w+', first_line)
                     if w not in STOP_WORDS and len(w) >= 3]
            if words:
                matched = sum(1 for w in words if w in summary_lower)
                conf = matched / len(words)
                results.append(CoverageResult(
                    "commit", c.message, conf >= MESSAGE_COVERAGE_THRESHOLD, conf
                ))
            else:
                results.append(CoverageResult("commit", c.message, False, 0.0))
    return results


def check_message_coverage(messages: list[HumanMessage], summary: str) -> list[CoverageResult]:
    """Check if human message content is represented in the summary."""
    results = []
    summary_lower = summary.lower()
    for m in messages:
        conf = _keyword_coverage(m.text, summary_lower)
        results.append(CoverageResult(
            "message", _truncate(m.text, 100), conf >= MESSAGE_COVERAGE_THRESHOLD, conf
        ))
    return results


def check_correction_coverage(corrections: list[HumanMessage], summary: str) -> list[CoverageResult]:
    """Check if corrections are represented in the summary."""
    results = []
    summary_lower = summary.lower()
    for c in corrections:
        conf = _keyword_coverage(c.text, summary_lower)
        results.append(CoverageResult(
            "correction", _truncate(c.text, 100), conf >= MESSAGE_COVERAGE_THRESHOLD, conf
        ))
    return results


def _keyword_coverage(text: str, summary_lower: str) -> float:
    """Compute fraction of meaningful keywords from text that appear in summary."""
    words = re.findall(r'\w+', text.lower())
    keywords = [w for w in words if w not in STOP_WORDS and len(w) >= 3]
    if not keywords:
        return 1.0  # Vacuously covered
    matched = sum(1 for w in keywords if w in summary_lower)
    return matched / len(keywords)


def _truncate(text: str, maxlen: int) -> str:
    """Truncate text for display."""
    text = text.replace("\n", " ").strip()
    if len(text) <= maxlen:
        return text
    return text[:maxlen - 3] + "..."


def _coverage_pct(results: list[CoverageResult]) -> float:
    """Compute percentage of covered items."""
    if not results:
        return 100.0  # Nothing to cover = fully covered
    covered = sum(1 for r in results if r.covered)
    return (covered / len(results)) * 100


def compare_segment(
    cumulative_gt: SegmentGroundTruth,
    summary_text: str,
    boundary: dict,
    segment_index: int,
) -> CompactionReport:
    """Compare cumulative ground truth against a compaction summary.

    Args:
        cumulative_gt: ground truth accumulated from all segments up to this point
        summary_text: the compaction summary text
        boundary: the compact_boundary record
        segment_index: which compaction this is (0-indexed)
    """
    meta = boundary.get("compactMetadata", {})

    file_cov = check_file_coverage(cumulative_gt.files_modified, summary_text)
    commit_cov = check_commit_coverage(cumulative_gt.git_commits, summary_text)
    msg_cov = check_message_coverage(cumulative_gt.human_messages, summary_text)
    corr_cov = check_correction_coverage(cumulative_gt.corrections, summary_text)

    all_coverage = file_cov + commit_cov + msg_cov + corr_cov

    return CompactionReport(
        segment_index=segment_index,
        trigger=meta.get("trigger", "unknown"),
        pre_tokens=meta.get("preTokens", 0),
        summary_length=len(summary_text),
        ground_truth=cumulative_gt,
        coverage=all_coverage,
        file_coverage_pct=_coverage_pct(file_cov),
        commit_coverage_pct=_coverage_pct(commit_cov),
        message_coverage_pct=_coverage_pct(msg_cov),
        correction_coverage_pct=_coverage_pct(corr_cov),
    )


def merge_ground_truths(gts: list[SegmentGroundTruth]) -> SegmentGroundTruth:
    """Merge multiple segment ground truths into a cumulative one."""
    files = []
    commits = []
    messages = []
    corrections = []
    tool_counts: dict[str, int] = {}
    seen_files = set()

    for gt in gts:
        for f in gt.files_modified:
            key = (f.path, f.action)
            if key not in seen_files:
                seen_files.add(key)
                files.append(f)
        commits.extend(gt.git_commits)
        messages.extend(gt.human_messages)
        corrections.extend(gt.corrections)
        for tool, count in gt.tool_counts.items():
            tool_counts[tool] = tool_counts.get(tool, 0) + count

    start = gts[0].start_time if gts else ""
    end = gts[-1].end_time if gts else ""

    return SegmentGroundTruth(
        segment_index=-1,  # cumulative, not a single segment
        start_time=start,
        end_time=end,
        files_modified=files,
        git_commits=commits,
        human_messages=messages,
        corrections=corrections,
        tool_counts=tool_counts,
    )


def compare_all(
    ground_truths: list[SegmentGroundTruth],
    boundaries: list[dict],
    summaries: list[dict],
) -> list[CompactionReport]:
    """Compare all compactions in a session.

    Summaries are cumulative — summary N covers segments 0..N.
    """
    from .extract import get_user_text

    reports = []
    for i, (boundary, summary_record) in enumerate(zip(boundaries, summaries)):
        # Cumulative ground truth: all segments up to and including segment i
        cumulative = merge_ground_truths(ground_truths[:i + 1])
        summary_text = get_user_text(summary_record)
        report = compare_segment(cumulative, summary_text, boundary, i)
        reports.append(report)

    return reports
