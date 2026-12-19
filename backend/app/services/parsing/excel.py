"""Excel and CSV parsers with strict row-level validation (docs/04 §4, 11 F5 & F9)."""

from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.constants import BLOOMS_LEVELS
from app.core.errors import AppError
from app.models.enums import ValidationSeverity
from app.services.parsing.validators import ParseResult, ValidationIssue

_ABSENT_TRUE = {"y", "yes", "true", "1", "a", "ab", "absent"}


def _default_bloom_verb(level: int) -> str:
    for item in BLOOMS_LEVELS:
        if item["level"] == level:
            return item["verbs"][0]
    return "apply"


def load_tabular(raw_bytes: bytes, filename: str) -> pd.DataFrame:
    ext = Path(filename or "").suffix.lower()
    try:
        if ext == ".csv":
            df = pd.read_csv(BytesIO(raw_bytes), dtype=object)
        elif ext == ".xlsx":
            df = pd.read_excel(BytesIO(raw_bytes), dtype=object, engine="openpyxl")
        else:
            raise AppError(
                "UNSUPPORTED_TABULAR_FORMAT",
                f"Expected .xlsx or .csv file, got '{ext}'.",
                400,
            )
    except AppError:
        raise
    except Exception as exc:
        raise AppError("FILE_PARSE_FAILED", f"Could not read tabular file: {exc}", 400) from exc

    df.columns = [str(c).strip() for c in df.columns]
    return df.dropna(how="all")


def _clean_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    text = str(val).strip()
    return "" if text.lower() in {"nan", "none"} else text


def _parse_decimal(val: Any) -> Decimal | None:
    text = _clean_str(val)
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _is_absent(val: Any) -> bool:
    return _clean_str(val).lower() in _ABSENT_TRUE


def parse_roster_file(raw_bytes: bytes, filename: str) -> ParseResult:
    df = load_tabular(raw_bytes, filename)
    result = ParseResult()
    required = {"roll_no", "pseudonym_name"}
    col_map = {c.lower(): c for c in df.columns}
    missing = required - set(col_map)
    if missing:
        result.issues.append(
            ValidationIssue(
                row_ref="header",
                field="columns",
                error_code="MISSING_COLUMNS",
                message=f"Missing required column(s): {', '.join(sorted(missing))}.",
            )
        )
        return result

    seen_rolls: set[str] = set()
    for idx, row in df.iterrows():
        row_ref = f"row {int(idx) + 2}"
        roll = _clean_str(row[col_map["roll_no"]])
        name = _clean_str(row[col_map["pseudonym_name"]])
        if not roll:
            result.issues.append(
                ValidationIssue(row_ref, "MISSING_ROLL_NO", "roll_no is required.", "roll_no")
            )
            continue
        if roll in seen_rolls:
            result.issues.append(
                ValidationIssue(
                    row_ref, "DUPLICATE_ROLL_NO", f"Duplicate roll number '{roll}'.", "roll_no"
                )
            )
            continue
        seen_rolls.add(roll)
        if not name:
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "MISSING_NAME",
                    f"pseudonym_name is required for {roll}.",
                    "pseudonym_name",
                )
            )
            continue

        division = _clean_str(row[col_map["division"]]) if "division" in col_map else "A"
        admission_year = 2024
        if "admission_year" in col_map:
            parsed_ay = _parse_decimal(row[col_map["admission_year"]])
            if parsed_ay is not None:
                admission_year = int(parsed_ay)
        year_of_study = 3
        if "year_of_study" in col_map:
            parsed_yr = _parse_decimal(row[col_map["year_of_study"]])
            if parsed_yr is not None:
                year_of_study = int(parsed_yr)

        result.rows.append(
            {
                "roll_no": roll,
                "pseudonym_name": name,
                "division": division or "A",
                "admission_year": admission_year,
                "year_of_study": year_of_study,
            }
        )

    result.summary = {"rows_found": len(df), "valid_rows": len(result.rows)}
    return result


def parse_cos_file(raw_bytes: bytes, filename: str) -> ParseResult:
    df = load_tabular(raw_bytes, filename)
    result = ParseResult()
    col_map = {c.lower(): c for c in df.columns}
    missing = {"code", "statement", "bloom_level"} - set(col_map)
    if missing:
        result.issues.append(
            ValidationIssue(
                "header",
                "MISSING_COLUMNS",
                f"Missing required column(s): {', '.join(sorted(missing))}.",
                "columns",
            )
        )
        return result

    seen_codes: set[str] = set()
    for idx, row in df.iterrows():
        row_ref = f"row {int(idx) + 2}"
        code = _clean_str(row[col_map["code"]]).upper()
        statement = _clean_str(row[col_map["statement"]])
        bloom_raw = _parse_decimal(row[col_map["bloom_level"]])
        verb = _clean_str(row[col_map["bloom_verb"]]) if "bloom_verb" in col_map else ""

        if not code:
            result.issues.append(
                ValidationIssue(row_ref, "MISSING_CO_CODE", "CO code is required.", "code")
            )
            continue
        if code in seen_codes:
            result.issues.append(
                ValidationIssue(row_ref, "DUPLICATE_CO_CODE", f"Duplicate CO '{code}'.", "code")
            )
            continue
        seen_codes.add(code)
        if len(statement) < 5:
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "INVALID_STATEMENT",
                    f"Statement for {code} must be at least 5 characters.",
                    "statement",
                )
            )
            continue
        if bloom_raw is None or bloom_raw != int(bloom_raw) or not (1 <= int(bloom_raw) <= 6):
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "INVALID_BLOOM_LEVEL",
                    f"bloom_level for {code} must be an integer 1–6.",
                    "bloom_level",
                )
            )
            continue
        lvl = int(bloom_raw)
        result.rows.append(
            {
                "code": code,
                "statement": statement,
                "bloom_level": lvl,
                "bloom_verb": verb or _default_bloom_verb(lvl),
            }
        )
    result.summary = {"rows_found": len(df), "valid_rows": len(result.rows)}
    return result


def parse_questions_file(raw_bytes: bytes, filename: str) -> ParseResult:
    df = load_tabular(raw_bytes, filename)
    result = ParseResult()
    col_map = {c.lower(): c for c in df.columns}
    missing = {"q_no", "text", "max_marks"} - set(col_map)
    if missing:
        result.issues.append(
            ValidationIssue(
                "header",
                "MISSING_COLUMNS",
                f"Missing required column(s): {', '.join(sorted(missing))}.",
                "columns",
            )
        )
        return result

    seen_q: set[str] = set()
    for idx, row in df.iterrows():
        row_ref = f"row {int(idx) + 2}"
        q_no = _clean_str(row[col_map["q_no"]])
        text = _clean_str(row[col_map["text"]])
        max_m = _parse_decimal(row[col_map["max_marks"]])
        if not q_no:
            result.issues.append(
                ValidationIssue(row_ref, "MISSING_Q_NO", "q_no is required.", "q_no")
            )
            continue
        if q_no in seen_q:
            result.issues.append(
                ValidationIssue(row_ref, "DUPLICATE_Q_NO", f"Duplicate question '{q_no}'.", "q_no")
            )
            continue
        seen_q.add(q_no)
        if not text:
            result.issues.append(
                ValidationIssue(row_ref, "MISSING_TEXT", f"Text required for {q_no}.", "text")
            )
            continue
        if max_m is None or max_m <= 0:
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "INVALID_MAX_MARKS",
                    f"max_marks for {q_no} must be > 0.",
                    "max_marks",
                )
            )
            continue

        bloom_level = None
        if "bloom_level" in col_map:
            b = _parse_decimal(row[col_map["bloom_level"]])
            if b is not None and b == int(b) and 1 <= int(b) <= 6:
                bloom_level = int(b)
        co_codes: list[str] = []
        if "co_codes" in col_map:
            raw_codes = _clean_str(row[col_map["co_codes"]])
            co_codes = [c.strip().upper() for c in raw_codes.split(",") if c.strip()]

        result.rows.append(
            {
                "q_no": q_no,
                "text": text,
                "max_marks": float(max_m),
                "bloom_level": bloom_level,
                "co_codes": co_codes,
            }
        )
    result.summary = {"rows_found": len(df), "valid_rows": len(result.rows)}
    return result


def parse_marks_file(
    raw_bytes: bytes,
    filename: str,
    *,
    question_max_marks: dict[str, Decimal],
    assessment_max_marks: Decimal,
    known_roll_nos: set[str] | None = None,
) -> ParseResult:
    """Parse question-wise OR total-only marks with strict validation.

    Detects: missing columns, duplicate roll_no, unknown roll_no (if known_roll_nos given),
    non-numeric marks, negative marks, marks > max_marks, and total-only LOW_GRANULARITY.
    """
    df = load_tabular(raw_bytes, filename)
    result = ParseResult()
    col_map = {c.lower(): c for c in df.columns}
    if "roll_no" not in col_map:
        result.issues.append(
            ValidationIssue("header", "MISSING_COLUMNS", "Column 'roll_no' is required.", "roll_no")
        )
        return result

    absent_col = col_map.get("is_absent")
    meta_cols = {col_map["roll_no"]}
    if absent_col:
        meta_cols.add(absent_col)
    data_cols = [c for c in df.columns if c not in meta_cols]

    if not data_cols:
        result.issues.append(
            ValidationIssue(
                "header",
                "MISSING_MARKS_COLUMNS",
                "Provide question columns (e.g. Q1(a)) or a 'total' column.",
                "columns",
            )
        )
        return result

    total_only = len(data_cols) == 1 and data_cols[0].lower() in {"total", "total_marks", "marks"}
    granularity = "total" if total_only else "question"

    if total_only:
        result.issues.append(
            ValidationIssue(
                row_ref="header",
                field=data_cols[0],
                error_code="LOW_GRANULARITY",
                message=(
                    "Marks supplied only as assessment totals. "
                    "Attainment will split proportionally across COs."
                ),
                severity=ValidationSeverity.warning,
            )
        )
    else:
        for col in data_cols:
            if col not in question_max_marks:
                result.issues.append(
                    ValidationIssue(
                        row_ref="header",
                        field=col,
                        error_code="UNKNOWN_QUESTION",
                        message=f"Question column '{col}' does not match any assessment question.",
                        severity=ValidationSeverity.error,
                    )
                )

    seen_rolls: set[str] = set()
    for idx, row in df.iterrows():
        row_ref = f"row {int(idx) + 2}"
        roll = _clean_str(row[col_map["roll_no"]])
        if not roll:
            result.issues.append(
                ValidationIssue(row_ref, "MISSING_ROLL_NO", "roll_no is required.", "roll_no")
            )
            continue
        if roll in seen_rolls:
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "DUPLICATE_ROLL_NO",
                    f"Duplicate roll number '{roll}'.",
                    "roll_no",
                )
            )
            continue
        seen_rolls.add(roll)

        if known_roll_nos is not None and roll not in known_roll_nos:
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "UNKNOWN_ROLL_NO",
                    f"Roll number '{roll}' is not in the enrolled student roster.",
                    "roll_no",
                )
            )
            continue

        absent = _is_absent(row[absent_col]) if absent_col else False
        scores: dict[str, float | None] = {}

        if total_only:
            col = data_cols[0]
            raw_val = row[col]
            if absent or _clean_str(raw_val) == "":
                scores["total"] = None
            else:
                num = _parse_decimal(raw_val)
                if num is None:
                    result.issues.append(
                        ValidationIssue(
                            row_ref,
                            "NON_NUMERIC_MARKS",
                            f"Non-numeric total marks '{raw_val}' for {roll}.",
                            col,
                        )
                    )
                    continue
                if num < 0:
                    result.issues.append(
                        ValidationIssue(
                            row_ref,
                            "NEGATIVE_MARKS",
                            f"Marks cannot be negative ({num}) for {roll}.",
                            col,
                        )
                    )
                    continue
                if num > assessment_max_marks:
                    result.issues.append(
                        ValidationIssue(
                            row_ref,
                            "MARKS_EXCEED_MAX",
                            f"Total {num} exceeds max marks {assessment_max_marks} for {roll}.",
                            col,
                        )
                    )
                    continue
                scores["total"] = float(num)
        else:
            for col in data_cols:
                if col not in question_max_marks:
                    continue
                raw_val = row[col]
                if absent or _clean_str(raw_val) == "":
                    scores[col] = None
                    continue
                num = _parse_decimal(raw_val)
                if num is None:
                    result.issues.append(
                        ValidationIssue(
                            row_ref,
                            "NON_NUMERIC_MARKS",
                            f"Non-numeric marks '{raw_val}' in {col} for {roll}.",
                            col,
                        )
                    )
                    continue
                max_m = question_max_marks[col]
                if num < 0:
                    result.issues.append(
                        ValidationIssue(
                            row_ref,
                            "NEGATIVE_MARKS",
                            f"Negative marks ({num}) in {col} for {roll}.",
                            col,
                        )
                    )
                    continue
                if num > max_m:
                    result.issues.append(
                        ValidationIssue(
                            row_ref,
                            "MARKS_EXCEED_MAX",
                            f"Marks {num} exceed max {max_m} in {col} for {roll}.",
                            col,
                        )
                    )
                    continue
                scores[col] = float(num)

        result.rows.append({"roll_no": roll, "is_absent": absent, "scores": scores})

    result.summary = {
        "rows_found": len(df),
        "valid_rows": len(result.rows),
        "granularity": granularity,
        "columns": data_cols,
        "error_count": result.error_count,
        "warning_count": result.warning_count,
    }
    return result


def parse_survey_file(raw_bytes: bytes, filename: str, *, valid_co_codes: set[str]) -> ParseResult:
    df = load_tabular(raw_bytes, filename)
    result = ParseResult()
    col_map = {c.lower(): c for c in df.columns}
    roll_col = col_map.get("roll_no")
    co_cols = [c for c in df.columns if c.upper() in valid_co_codes]

    if not co_cols:
        result.issues.append(
            ValidationIssue(
                "header",
                "MISSING_CO_COLUMNS",
                "No CO rating columns matched this subject's Course Outcomes.",
                "columns",
            )
        )
        return result

    for idx, row in df.iterrows():
        row_ref = f"row {int(idx) + 2}"
        roll = _clean_str(row[roll_col]) if roll_col else ""
        ratings: dict[str, int] = {}
        for col in co_cols:
            raw_val = _clean_str(row[col])
            if not raw_val:
                continue
            num = _parse_decimal(raw_val)
            if num is None or num != int(num) or not (1 <= int(num) <= 5):
                result.issues.append(
                    ValidationIssue(
                        row_ref,
                        "INVALID_RATING",
                        f"Survey rating '{raw_val}' in {col} must be an integer 1–5.",
                        col,
                    )
                )
                continue
            ratings[col.upper()] = int(num)
        if ratings:
            result.rows.append({"roll_no": roll or None, "ratings": ratings})

    result.summary = {"rows_found": len(df), "valid_rows": len(result.rows), "co_columns": co_cols}
    return result


def parse_attendance_file(raw_bytes: bytes, filename: str) -> ParseResult:
    df = load_tabular(raw_bytes, filename)
    result = ParseResult()
    col_map = {c.lower(): c for c in df.columns}
    missing = {"roll_no", "attendance_pct"} - set(col_map)
    if missing:
        result.issues.append(
            ValidationIssue(
                "header",
                "MISSING_COLUMNS",
                f"Missing required column(s): {', '.join(sorted(missing))}.",
                "columns",
            )
        )
        return result

    seen: set[str] = set()
    for idx, row in df.iterrows():
        row_ref = f"row {int(idx) + 2}"
        roll = _clean_str(row[col_map["roll_no"]])
        pct = _parse_decimal(row[col_map["attendance_pct"]])
        if not roll:
            result.issues.append(
                ValidationIssue(row_ref, "MISSING_ROLL_NO", "roll_no is required.", "roll_no")
            )
            continue
        if roll in seen:
            result.issues.append(
                ValidationIssue(
                    row_ref, "DUPLICATE_ROLL_NO", f"Duplicate roll '{roll}'.", "roll_no"
                )
            )
            continue
        seen.add(roll)
        if pct is None or not (Decimal("0") <= pct <= Decimal("100")):
            result.issues.append(
                ValidationIssue(
                    row_ref,
                    "INVALID_ATTENDANCE_PCT",
                    f"attendance_pct for {roll} must be between 0 and 100.",
                    "attendance_pct",
                )
            )
            continue
        result.rows.append({"roll_no": roll, "attendance_pct": float(pct)})

    result.summary = {"rows_found": len(df), "valid_rows": len(result.rows)}
    return result
