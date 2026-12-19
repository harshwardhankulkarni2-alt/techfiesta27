"""Pydantic output schemas & code-existence guardrails for AI tasks (docs/06 §3, §8)."""

from typing import Literal

from pydantic import BaseModel, Field

PROMPT_VERSION = "v1"


class CoQualityItem(BaseModel):
    co_code: str
    quality_score: int = Field(ge=0, le=100)
    bloom_level: int = Field(ge=1, le=6)
    bloom_verb: str
    issues: list[str] = Field(default_factory=list)
    rewrite: str
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class CoQualityOutput(BaseModel):
    items: list[CoQualityItem]


class MappingPairSuggestion(BaseModel):
    target: str  # PO1..PO12 or PSO1..PSO3
    strength: int = Field(ge=1, le=3)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class CoMappingGroup(BaseModel):
    co_code: str
    mappings: list[MappingPairSuggestion] = Field(default_factory=list)


class CoPoMapOutput(BaseModel):
    items: list[CoMappingGroup]


class QuestionCoWeight(BaseModel):
    co_code: str
    weight: float = Field(gt=0.0, le=1.0)


class QuestionCoMapItem(BaseModel):
    q_no: str
    co_codes: list[QuestionCoWeight]
    bloom_level: int = Field(ge=1, le=6)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class QuestionCoMapOutput(BaseModel):
    items: list[QuestionCoMapItem]


class CoverageFinding(BaseModel):
    type: str
    co_code: str | None = None
    message: str
    severity: Literal["mild", "moderate", "critical"] = "mild"


class CoverageOutput(BaseModel):
    findings: list[CoverageFinding] = Field(default_factory=list)
    summary: str


class TeachingSuggestionItem(BaseModel):
    co_code: str
    suggestion: str
    activity_type: Literal["lecture", "lab", "case_study", "quiz", "project", "flipped"]
    rationale: str
    confidence: float = Field(default=0.72, ge=0.0, le=1.0)


class TeachingOutput(BaseModel):
    items: list[TeachingSuggestionItem] = Field(default_factory=list)


class RemedialIntervention(BaseModel):
    type: Literal[
        "remedial_session",
        "targeted_assignment",
        "revised_teaching",
        "re_assessment",
        "other",
    ]
    title: str
    description: str
    target_group: str
    effort: Literal["low", "med", "high"] = "med"
    expected_impact: str
    confidence: float = Field(default=0.72, ge=0.0, le=1.0)


class RemedialOutput(BaseModel):
    co_code: str
    interventions: list[RemedialIntervention] = Field(default_factory=list)
    probable_causes: list[str] = Field(default_factory=list)


class MaterialTopicsOutput(BaseModel):
    topics: list[str] = Field(default_factory=list)
    bloom_signals: list[str] = Field(default_factory=list)
    related_units: list[int] = Field(default_factory=list)


def validate_and_filter_co_quality(
    output: CoQualityOutput, *, valid_co_codes: set[str]
) -> tuple[list[CoQualityItem], list[str]]:
    valid: list[CoQualityItem] = []
    rejected: list[str] = []
    for item in output.items:
        code = item.co_code.strip().upper()
        if code not in valid_co_codes:
            rejected.append(f"Unknown CO code '{item.co_code}' in co_quality output.")
            continue
        item.co_code = code
        item.bloom_level = max(1, min(6, item.bloom_level))
        valid.append(item)
    return valid, rejected


def validate_and_filter_co_po_map(
    output: CoPoMapOutput,
    *,
    valid_co_codes: set[str],
    valid_target_codes: set[str],
) -> tuple[list[CoMappingGroup], list[str]]:
    valid_groups: list[CoMappingGroup] = []
    rejected: list[str] = []
    for grp in output.items:
        co_code = grp.co_code.strip().upper()
        if co_code not in valid_co_codes:
            rejected.append(f"Unknown CO code '{grp.co_code}' in co_po_map output.")
            continue
        clean_mappings: list[MappingPairSuggestion] = []
        for m in grp.mappings:
            target = m.target.strip().upper()
            if target not in valid_target_codes:
                rejected.append(f"Unknown target '{m.target}' for {co_code}.")
                continue
            m.target = target
            m.strength = max(1, min(3, m.strength))
            clean_mappings.append(m)
        valid_groups.append(CoMappingGroup(co_code=co_code, mappings=clean_mappings))
    return valid_groups, rejected


def validate_and_filter_question_map(
    output: QuestionCoMapOutput,
    *,
    valid_q_nos: set[str],
    valid_co_codes: set[str],
) -> tuple[list[QuestionCoMapItem], list[str]]:
    valid: list[QuestionCoMapItem] = []
    rejected: list[str] = []
    q_lookup = {q.upper(): q for q in valid_q_nos}
    for item in output.items:
        q_key = item.q_no.strip().upper()
        if q_key not in q_lookup:
            rejected.append(f"Unknown question '{item.q_no}' in question_co_map output.")
            continue
        clean_cos: list[QuestionCoWeight] = []
        for link in item.co_codes:
            co_code = link.co_code.strip().upper()
            if co_code not in valid_co_codes:
                rejected.append(f"Unknown CO code '{link.co_code}' for question {item.q_no}.")
                continue
            clean_cos.append(QuestionCoWeight(co_code=co_code, weight=link.weight))
        if not clean_cos:
            continue
        # Normalize weights to sum to 1.0
        total_w = sum(c.weight for c in clean_cos)
        if total_w > 0:
            clean_cos = [
                QuestionCoWeight(co_code=c.co_code, weight=round(c.weight / total_w, 3))
                for c in clean_cos
            ]
        item.q_no = q_lookup[q_key]
        item.co_codes = clean_cos
        item.bloom_level = max(1, min(6, item.bloom_level))
        valid.append(item)
    return valid, rejected
