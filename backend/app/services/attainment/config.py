"""Pure Pydantic models for the deterministic NBA attainment engine (docs/07)."""

from typing import Literal

from pydantic import BaseModel, Field

ENGINE_VERSION = "1.0.0"
EPS = 1e-9


class AttainmentSettingsInput(BaseModel):
    target_marks_pct: float = 60.0
    level3_min_pct: float = 70.0
    level2_min_pct: float = 60.0
    level1_min_pct: float = 50.0
    direct_weight: float = 0.8
    indirect_weight: float = 0.2
    co_target_level: float = 2.0
    po_target_level: float = 2.0
    rollup_weighting: Literal["credits", "equal"] = "credits"


class CoItem(BaseModel):
    co_id: str
    code: str
    statement: str = ""
    bloom_level: int = 3
    target_level: float | None = None


class OutcomeItem(BaseModel):
    outcome_id: str
    code: str
    title: str = ""


class QuestionItem(BaseModel):
    question_id: str
    assessment_id: str
    q_no: str
    max_marks: float
    bloom_level: int | None = None
    co_weights: dict[str, float] = Field(default_factory=dict)  # co_id -> weight (sums to 1)


class AssessmentItem(BaseModel):
    assessment_id: str
    name: str
    type: str  # internal | end_sem | assignment | practical | oral | project
    max_marks: float
    weight: float
    questions: list[QuestionItem] = Field(default_factory=list)


class MarkRow(BaseModel):
    assessment_id: str
    student_id: str
    roll_no: str = ""
    question_id: str | None = None  # None => total-only assessment mark
    marks_obtained: float | None = None
    is_absent: bool = False


class SurveyRow(BaseModel):
    co_id: str
    rating: int  # 1-5


class EngineInputs(BaseModel):
    cos: list[CoItem]
    pos: list[OutcomeItem] = Field(default_factory=list)
    psos: list[OutcomeItem] = Field(default_factory=list)
    co_po_matrix: dict[str, dict[str, int]] = Field(default_factory=dict)  # co_id -> {po_id: 1..3}
    co_pso_matrix: dict[str, dict[str, int]] = Field(
        default_factory=dict
    )  # co_id -> {pso_id: 1..3}
    assessments: list[AssessmentItem] = Field(default_factory=list)
    marks: list[MarkRow] = Field(default_factory=list)
    surveys: list[SurveyRow] = Field(default_factory=list)
    attendance_by_student: dict[str, float] = Field(default_factory=dict)  # student_id -> pct
    previous_co_levels: dict[str, float] = Field(default_factory=dict)  # co_code -> final_level


class ToolCoMetric(BaseModel):
    assessment_id: str
    assessment_name: str
    assessment_type: str
    weight: float
    max_co_marks: float
    students_evaluated: int
    students_attained: int
    students_excluded: int
    pct_attained: float
    level: int
    granularity: Literal["question", "total"]


class CoTrace(BaseModel):
    co_id: str
    co_code: str
    tools_used: list[ToolCoMetric] = Field(default_factory=list)
    questions_mapped: list[dict] = Field(default_factory=list)
    students_evaluated: int = 0
    students_excluded: int = 0
    excluded_roll_nos: list[str] = Field(default_factory=list)
    thresholds_used: dict = Field(default_factory=dict)
    survey_count: int = 0
    survey_mean: float | None = None
    direct_level: float | None = None
    indirect_level: float | None = None
    final_level: float | None = None
    cohort_bands: dict[str, int] = Field(default_factory=dict)
    below_target_roll_nos: list[str] = Field(default_factory=list)
    attendance_correlation: float | None = None


class CoResult(BaseModel):
    co_id: str
    co_code: str
    students_evaluated: int
    internal_pct_attained: float | None = None
    internal_level: float | None = None
    end_sem_pct_attained: float | None = None
    end_sem_level: float | None = None
    other_tools: list[dict] = Field(default_factory=list)
    direct_level: float | None = None
    indirect_level: float | None = None
    final_level: float | None = None
    target_level: float
    is_weak: bool = False
    severity: Literal["mild", "moderate", "critical"] | None = None
    gap: float = 0.0
    granularity: Literal["question", "total"] = "question"
    is_assessed: bool = True
    marks_share_pct: float = 0.0
    trace: CoTrace


class OutcomeResult(BaseModel):
    outcome_id: str
    code: str
    course_level: float
    contributing_cos: list[str] = Field(default_factory=list)
    weights_used: dict[str, int] = Field(default_factory=dict)


class EngineResult(BaseModel):
    engine_version: str = ENGINE_VERSION
    co_results: list[CoResult]
    po_results: list[OutcomeResult]
    pso_results: list[OutcomeResult]
    warnings: list[str] = Field(default_factory=list)
    student_co_pcts: dict[str, dict[str, float]] = Field(default_factory=dict)  # co_id->{stu:pct}
