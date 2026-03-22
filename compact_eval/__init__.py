"""compact-eval — compaction quality analyzer for Claude Code transcripts."""

from dataclasses import dataclass, field


@dataclass
class FileAction:
    path: str
    action: str  # "write", "edit", "read"


@dataclass
class GitCommit:
    message: str
    timestamp: str


@dataclass
class HumanMessage:
    text: str
    timestamp: str
    is_correction: bool  # matched correction patterns


@dataclass
class SegmentGroundTruth:
    segment_index: int
    start_time: str
    end_time: str
    files_modified: list[FileAction] = field(default_factory=list)
    git_commits: list[GitCommit] = field(default_factory=list)
    human_messages: list[HumanMessage] = field(default_factory=list)
    corrections: list[HumanMessage] = field(default_factory=list)
    tool_counts: dict[str, int] = field(default_factory=dict)


@dataclass
class CoverageResult:
    item_type: str  # "file", "commit", "message", "correction"
    item_text: str
    covered: bool
    confidence: float  # 0.0-1.0


@dataclass
class CompactionReport:
    segment_index: int
    trigger: str  # "auto" or "manual"
    pre_tokens: int
    summary_length: int  # chars
    ground_truth: SegmentGroundTruth
    coverage: list[CoverageResult] = field(default_factory=list)
    file_coverage_pct: float = 0.0
    commit_coverage_pct: float = 0.0
    message_coverage_pct: float = 0.0
    correction_coverage_pct: float = 0.0
