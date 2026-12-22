from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Any, Literal, cast

from pydantic import BaseModel, Field, ValidationError, model_validator

Severity = Literal["fix", "review", "info"]
JobKind = Literal["fix", "audit"]
JobSource = Literal["download", "button", "timer", "auto"]
JobStatus = Literal["queued", "running", "done", "failed"]
Outcome = Literal["fixed", "partly_fixed", "unchanged"]
Confidence = Literal["", "high", "medium", "low"]

SEVERITIES: tuple[Severity, ...] = ("fix", "review", "info")
ACTIONABLE: tuple[Severity, ...] = ("fix", "review")
UNTOUCHABLE_CODES = frozenset({"incomplete", "missing"})
WARNING_CODES = frozenset({"video-codec"})
LOSSLESS_REVIEW_CODES = frozenset({"default-audio", "untagged-audio", "untagged-subs", "extras-folder"})
BASIC_FIXES: frozenset[tuple[str, Severity]] = frozenset(
    {("default-audio", "review"), ("extras-folder", "review"), ("misplaced", "fix")}
)


class Finding(BaseModel):
    code: str
    severity: Severity
    detail: str
    path: str = ""
    count: int = 1

    @property
    def basic(self) -> bool:
        return (self.code, self.severity) in BASIC_FIXES

    @property
    def fixable(self) -> bool:
        return self.severity in ACTIONABLE and self.code not in WARNING_CODES

    def fixed_unattended(self, *, ai: bool) -> bool:
        if not self.fixable:
            return False
        if not ai:
            return self.basic
        return self.severity == "fix" or self.code in LOSSLESS_REVIEW_CODES


class AuditItem(BaseModel):
    path: str
    kind: Literal["movie", "show"]
    videos: int = 0
    torrent: str = ""
    jellyfin: str = ""
    findings: list[Finding] = Field(default_factory=list[Finding])

    @property
    def name(self) -> str:
        return PurePosixPath(self.path).name

    @property
    def severity(self) -> Severity | None:
        found = {finding.severity for finding in self.findings}
        return next((severity for severity in SEVERITIES if severity in found), None)

    @property
    def problem_findings(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.severity in ACTIONABLE]

    @property
    def fixable(self) -> bool:
        codes = {finding.code for finding in self.findings}
        return any(finding.fixable for finding in self.findings) and not codes & UNTOUCHABLE_CODES

    @property
    def takes_note(self) -> bool:
        return not {finding.code for finding in self.findings} & UNTOUCHABLE_CODES

    @property
    def needs_ai(self) -> bool:
        return self.fixable and any(finding.fixable and not finding.basic for finding in self.findings)

    def fixable_by(self, *, ai: bool) -> bool:
        return self.fixable and (ai or any(finding.basic for finding in self.findings))

    def fixed_unattended(self, *, ai: bool) -> bool:
        return self.fixable and any(finding.fixed_unattended(ai=ai) for finding in self.findings)

    @property
    def problems(self) -> str:
        codes = {finding.code for finding in self.findings if finding.fixable}
        return ",".join(sorted(codes))


class Audit(BaseModel):
    checked_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)
    items: list[AuditItem] = Field(default_factory=list[AuditItem])


class Report(BaseModel):
    outcome: Outcome
    title: str = ""
    path: str = ""
    confidence: Confidence = ""
    summary: str = ""
    was: list[str] = Field(default_factory=list)
    did: list[str] = Field(default_factory=list)
    checked: list[str] = Field(default_factory=list)
    left_alone: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str = ""
    torrents_dropped: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def old_questions_become_warnings(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        report = {**cast("dict[str, Any]", data)}
        if "needs_you" in report:
            report["warnings"] = [*report.get("warnings", []), *report.pop("needs_you")]
        return report


class Job(BaseModel):
    id: str
    kind: JobKind
    source: JobSource
    path: str = ""
    problems: str = ""
    note: str = ""
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    status: JobStatus = "queued"
    exit_code: int | None = None
    error: str = ""
    report: str = ""
    report_json: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float | None = None

    @property
    def name(self) -> str:
        return PurePosixPath(self.path).name

    @property
    def details(self) -> Report | None:
        try:
            return Report.model_validate_json(self.report_json)
        except ValidationError:
            return None

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens + self.cache_read_tokens + self.cache_write_tokens

    @property
    def duration(self) -> timedelta | None:
        if not (self.started_at and self.finished_at):
            return None
        return self.finished_at - self.started_at


class Spend(BaseModel):
    days: int
    runs: int = 0
    tokens: int = 0
    cost_usd: float = 0.0


class Health(BaseModel):
    ai: bool = False
    billed: bool = False
    audio_languages: list[str] = Field(default_factory=list[str])
    subtitle_languages: list[str] = Field(default_factory=list[str])
    dub_first: bool = False
    checked_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)
    items: list[AuditItem] = Field(default_factory=list[AuditItem])
    correctable: list[AuditItem] = Field(default_factory=list[AuditItem])
    clean: int = 0
    pending: list[Job] = Field(default_factory=list[Job])
    history: list[Job] = Field(default_factory=list[Job])
    earlier: int = 0
    last_fixes: dict[str, Job] = Field(default_factory=dict)
    spend: Spend

    @property
    def automatic(self) -> dict[Severity, frozenset[str]]:
        if self.ai:
            return {"fix": frozenset(), "review": LOSSLESS_REVIEW_CODES}
        return {
            severity: frozenset(code for code, basic_severity in BASIC_FIXES if basic_severity == severity)
            for severity in ACTIONABLE
        }

    @property
    def warning_codes(self) -> frozenset[str]:
        return WARNING_CODES

    @property
    def busy_paths(self) -> set[str]:
        return {job.path for job in self.pending if job.kind == "fix"}

    @property
    def auditing(self) -> bool:
        return any(job.kind == "audit" for job in self.pending)

    @property
    def counts(self) -> dict[Severity, int]:
        return {severity: sum(1 for item in self.items if item.severity == severity) for severity in ACTIONABLE}
