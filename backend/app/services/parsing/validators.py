from dataclasses import dataclass, field
from typing import Any

from app.models.enums import ValidationSeverity


@dataclass
class ValidationIssue:
    row_ref: str
    error_code: str
    message: str
    field: str | None = None
    severity: ValidationSeverity = ValidationSeverity.error


@dataclass
class ParseResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ValidationSeverity.error)

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.severity == ValidationSeverity.warning)

    @property
    def can_commit(self) -> bool:
        return self.error_count == 0
