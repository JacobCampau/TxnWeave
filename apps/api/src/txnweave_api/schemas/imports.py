"""The CSV import report.

A report exists only for files with a valid marker. Messages never hold more than the
last 4 digits of a card number.
"""

from typing import Literal

from pydantic import BaseModel

from txnweave_api.schemas.investigation import InvestigationOut

ProblemCode = Literal[
    "invalid_format",
    "missing_required",
    "out_of_range",
    "duplicate_key",
    "unknown_parent_ref",
    "parent_skipped",
    "invalid_activation",
    "invalid_setting",
    "indistinct_styles",
    "unknown_section",
]


class ImportProblem(BaseModel):
    severity: Literal["error", "warning"]  # error: the row was skipped; warning: it was imported
    section: str
    row: int | None  # the row number in the file, counting from 1
    field: str | None  # a column name
    code: ProblemCode
    message: str


class ImportCounts(BaseModel):
    rows_read: int
    documents_imported: int
    rows_skipped: int


class ImportReport(BaseModel):
    format_version: int  # the version read from the file's marker: 1 or 2
    counts: ImportCounts
    problems: list[ImportProblem]


class ImportResult(BaseModel):
    """The response to a real (not dry-run) import: 201."""

    investigation: InvestigationOut
    report: ImportReport
