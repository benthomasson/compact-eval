"""compact-eval CLI — compaction quality analyzer for Claude Code transcripts."""

import sys
import argparse

from .extract import extract_all, scan_projects
from .compare import compare_all
from .report import (
    format_text_report, format_json_report,
    format_scan_results, format_extract_results,
)


def cmd_extract(args):
    ground_truths, boundaries, summaries = extract_all(args.jsonl)
    print(format_extract_results(ground_truths, boundaries))


def cmd_compare(args):
    ground_truths, boundaries, summaries = extract_all(args.jsonl)
    if not boundaries:
        print("No compactions found in this file.")
        return
    reports = compare_all(ground_truths, boundaries, summaries)
    for r in reports:
        print(f"Compaction {r.segment_index + 1}: "
              f"files={r.file_coverage_pct:.0f}% "
              f"commits={r.commit_coverage_pct:.0f}% "
              f"messages={r.message_coverage_pct:.0f}% "
              f"corrections={r.correction_coverage_pct:.0f}%")


def cmd_report(args):
    ground_truths, boundaries, summaries = extract_all(args.jsonl)
    if not boundaries:
        print("No compactions found in this file.")
        return
    reports = compare_all(ground_truths, boundaries, summaries)
    if args.json:
        print(format_json_report(reports))
    else:
        print(format_text_report(reports, args.jsonl))


def cmd_scan(args):
    results = scan_projects(args.dir)
    print(format_scan_results(results))


def main():
    parser = argparse.ArgumentParser(
        prog="compact-eval",
        description="Compaction quality analyzer for Claude Code transcripts",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # extract
    extract_p = sub.add_parser("extract", help="Extract ground truth from JSONL segments")
    extract_p.add_argument("jsonl", help="Path to JSONL transcript file")

    # compare
    compare_p = sub.add_parser("compare", help="Compare ground truth against compaction summaries")
    compare_p.add_argument("jsonl", help="Path to JSONL transcript file")

    # report
    report_p = sub.add_parser("report", help="Full coverage report")
    report_p.add_argument("jsonl", help="Path to JSONL transcript file")
    report_p.add_argument("--json", action="store_true", help="Output as JSON")

    # scan
    scan_p = sub.add_parser("scan", help="Scan for JSONL files with compactions")
    scan_p.add_argument("--dir", default=None, help="Directory to scan (default: ~/.claude/projects/)")

    args = parser.parse_args()
    commands = {
        "extract": cmd_extract,
        "compare": cmd_compare,
        "report": cmd_report,
        "scan": cmd_scan,
    }
    commands[args.command](args)
