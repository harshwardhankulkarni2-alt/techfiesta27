"""Genuine heuristic offline mock engine for all AI tasks (docs/06 §2).

Used when AI_MODE=mock or when live/cache fall back. Always marked source='mock'.
"""

import re
from typing import Any

from app.services.ai.schemas import (
    CoMappingGroup,
    CoPoMapOutput,
    CoQualityItem,
    CoQualityOutput,
    CoverageFinding,
    CoverageOutput,
    MappingPairSuggestion,
    MaterialTopicsOutput,
    QuestionCoMapItem,
    QuestionCoMapOutput,
    QuestionCoWeight,
    RemedialIntervention,
    RemedialOutput,
    TeachingOutput,
    TeachingSuggestionItem,
)

BLOOM_LEXICON: list[tuple[int, list[str]]] = [
    (6, ["design", "create", "develop", "formulate", "construct", "build", "architect"]),
    (5, ["evaluate", "justify", "critique", "assess", "defend", "select", "recommend"]),
    (4, ["analyze", "analyse", "compare", "contrast", "differentiate", "examine", "investigate"]),
    (3, ["apply", "solve", "implement", "write", "compute", "use", "demonstrate", "decompose"]),
    (2, ["explain", "describe", "summarize", "classify", "illustrate", "interpret"]),
    (1, ["define", "list", "state", "recall", "identify", "name"]),
]

VAGUE_VERBS = {"know", "understand", "learn", "appreciate", "familiar"}

STOP_WORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "from",
    "this",
    "what",
    "when",
    "where",
    "which",
    "their",
    "into",
    "using",
    "given",
    "are",
    "was",
    "were",
    "have",
    "has",
    "had",
    "not",
    "but",
    "can",
    "will",
    "should",
    "about",
    "how",
    "why",
    "explain",
    "define",
    "write",
    "describe",
    "design",
    "analyze",
    "apply",
    "use",
    "short",
    "note",
    "notes",
    "example",
    "examples",
    "suitable",
    "detail",
}

PO_KEYWORD_RULES: dict[str, list[str]] = {
    "PO1": ["knowledge", "fundamental", "principle", "algorithm", "query", "sql", "schema", "data"],
    "PO2": ["analyze", "analyse", "problem", "serializability", "conflict", "compare", "evaluate"],
    "PO3": [
        "design",
        "develop",
        "construct",
        "schema",
        "diagram",
        "solution",
        "decompose",
        "build",
    ],
    "PO4": ["investigate", "experiment", "benchmark", "transaction", "recoverability", "schedule"],
    "PO5": ["tool", "sql", "nosql", "framework", "modern", "software", "database", "mongodb"],
    "PO6": ["society", "health", "safety", "public", "social"],
    "PO7": ["environment", "sustain", "energy", "green"],
    "PO8": ["ethic", "privacy", "security", "integrity"],
    "PO9": ["team", "collaborat", "group", "individual"],
    "PO10": ["communicate", "report", "present", "document"],
    "PO11": ["project", "manage", "finance", "cost", "schedule"],
    "PO12": ["learn", "lifelong", "emerging", "new"],
}

PSO_KEYWORD_RULES: dict[str, list[str]] = {
    "PSO1": ["design", "develop", "software", "schema", "diagram", "application", "framework"],
    "PSO2": ["data", "sql", "nosql", "database", "transaction", "security", "network", "query"],
    "PSO3": ["quality", "practice", "standard", "testing", "normalization", "bcnf", "industry"],
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in STOP_WORDS}


def detect_bloom(text: str) -> tuple[int, str, float]:
    words = re.findall(r"[a-zA-Z]+", (text or "").lower())
    for level, verbs in BLOOM_LEXICON:
        for v in verbs:
            if v in words[:6]:
                return level, v, 0.74
    for level, verbs in BLOOM_LEXICON:
        for v in verbs:
            if v in words:
                return level, v, 0.65
    return 2, "explain", 0.55


def _detect_action_verbs(statement: str) -> list[str]:
    words = re.findall(r"[a-zA-Z]+", (statement or "").lower())
    all_verbs = {v for _, vs in BLOOM_LEXICON for v in vs} | VAGUE_VERBS
    found: list[str] = []
    for w in words:
        if w in all_verbs and w not in found:
            found.append(w)
    return found


def mock_co_quality(payload: dict[str, Any]) -> dict[str, Any]:
    cos = payload.get("cos", [])
    items: list[CoQualityItem] = []

    for co in cos:
        code = co["code"]
        stmt = (co.get("statement") or "").strip()
        lower = stmt.lower()
        words = stmt.split()
        issues: list[str] = []
        score = 90

        first_word = re.sub(r"[^a-z]", "", words[0].lower()) if words else ""
        has_vague = first_word in VAGUE_VERBS or any(
            phrase in lower for phrase in ("be aware", "familiar with")
        )
        if has_vague:
            issues.append(f"Uses vague non-measurable verb '{first_word or 'understand'}'")
            score -= 28

        if len(words) < 6:
            issues.append("Statement is too brief; missing context or condition")
            score -= 14
        elif len(words) > 30:
            issues.append("Statement is overly verbose; consider tightening")
            score -= 8

        # Multiple outcomes heuristic
        verbs = _detect_action_verbs(stmt)
        if " and " in lower and len(verbs) >= 2:
            issues.append(f"Combines multiple action verbs ({', '.join(verbs[:2])})")
            score -= 15

        bloom_level, bloom_verb, conf = detect_bloom(stmt)
        rewrite = stmt
        if has_vague:
            if "normaliz" in lower:
                rewrite = (
                    "Apply normalization techniques to decompose relational schemas up to BCNF."
                )
                bloom_level, bloom_verb = 3, "apply"
            elif "transaction" in lower or "concurrency" in lower:
                rewrite = (
                    "Analyze transaction schedules for conflict serializability and recoverability."
                )
                bloom_level, bloom_verb = 4, "analyze"
            else:
                rest = " ".join(words[1:]).rstrip(".")
                rewrite = f"Apply concepts of {rest} to solve domain problems."
                bloom_level, bloom_verb = 3, "apply"
        elif " and " in lower and len(verbs) >= 2:
            rewrite = f"{stmt.rstrip('.')} (consider splitting into two single-verb COs)."

        score = max(35, min(95, score))
        rationale = (
            "Heuristic ABCD check passed with measurable Bloom verb."
            if not issues
            else "Heuristic ABCD check flagged: " + "; ".join(issues) + "."
        )
        items.append(
            CoQualityItem(
                co_code=code,
                quality_score=score,
                bloom_level=bloom_level,
                bloom_verb=bloom_verb,
                issues=issues,
                rewrite=rewrite,
                confidence=round(conf, 2),
                rationale=rationale,
            )
        )
    return CoQualityOutput(items=items).model_dump()


def mock_co_po_map(payload: dict[str, Any]) -> dict[str, Any]:
    cos = payload.get("cos", [])
    pos = payload.get("pos", [])
    psos = payload.get("psos", [])
    po_codes = {p["code"] for p in pos}
    pso_codes = {p["code"] for p in psos}
    groups: list[CoMappingGroup] = []

    for co in cos:
        text = (co.get("statement") or "").lower()
        scored_po: list[tuple[str, int, float, str]] = []
        for po_code, keywords in PO_KEYWORD_RULES.items():
            if po_code not in po_codes:
                continue
            hits = [k for k in keywords if k in text]
            if not hits:
                continue
            strength = 3 if len(hits) >= 2 else 2
            conf = min(0.88, 0.58 + 0.12 * len(hits))
            scored_po.append((po_code, strength, conf, f"Matched keywords: {', '.join(hits[:3])}"))

        scored_po.sort(key=lambda x: (-x[1], -x[2], x[0]))
        mappings = [
            MappingPairSuggestion(target=c, strength=s, confidence=round(cf, 2), rationale=rat)
            for c, s, cf, rat in scored_po[:5]
        ]

        if not mappings and "PO1" in po_codes:
            mappings.append(
                MappingPairSuggestion(
                    target="PO1",
                    strength=2,
                    confidence=0.52,
                    rationale="Default foundational engineering knowledge alignment.",
                )
            )

        for pso_code, keywords in PSO_KEYWORD_RULES.items():
            if pso_code not in pso_codes:
                continue
            hits = [k for k in keywords if k in text]
            if hits:
                mappings.append(
                    MappingPairSuggestion(
                        target=pso_code,
                        strength=3 if len(hits) >= 2 else 2,
                        confidence=round(min(0.85, 0.60 + 0.10 * len(hits)), 2),
                        rationale=f"PSO keyword overlap: {', '.join(hits[:3])}",
                    )
                )

        groups.append(CoMappingGroup(co_code=co["code"], mappings=mappings))
    return CoPoMapOutput(items=groups).model_dump()


def mock_question_co_map(payload: dict[str, Any]) -> dict[str, Any]:
    questions = payload.get("questions", [])
    cos = payload.get("cos", [])
    items: list[QuestionCoMapItem] = []

    co_tokens = {co["code"]: _tokens(co.get("statement", "")) for co in cos}

    for q in questions:
        q_text = q.get("text", "")
        q_tok = _tokens(q_text)
        best_code = cos[0]["code"] if cos else "CO1"
        best_score = 0.0
        best_overlap: list[str] = []

        for co in cos:
            code = co["code"]
            ct = co_tokens.get(code, set())
            if not ct:
                continue
            overlap = q_tok & ct
            score = len(overlap) / max(min(len(q_tok), len(ct)), 1)
            if score > best_score:
                best_score = score
                best_code = code
                best_overlap = sorted(overlap)

        bloom_level, _, b_conf = detect_bloom(q_text)
        conf = max(0.45, min(0.88, round(0.45 + 0.45 * best_score, 2))) if best_score > 0 else 0.42
        rationale = (
            f"Keyword overlap with {best_code}: {', '.join(best_overlap[:4])}."
            if best_overlap
            else f"Low lexical overlap (conf {b_conf:.2f}); defaulted to {best_code} for review."
        )
        items.append(
            QuestionCoMapItem(
                q_no=q["q_no"],
                co_codes=[QuestionCoWeight(co_code=best_code, weight=1.0)],
                bloom_level=bloom_level,
                confidence=conf,
                rationale=rationale,
            )
        )
    return QuestionCoMapOutput(items=items).model_dump()


def mock_coverage(payload: dict[str, Any]) -> dict[str, Any]:
    gaps = payload.get("gaps", [])
    findings = [
        CoverageFinding(
            type=g.get("code", "GAP"),
            co_code=g.get("entity"),
            message=g.get("message", ""),
            severity=g.get("severity", "mild")
            if g.get("severity") in {"mild", "moderate", "critical"}
            else "mild",
        )
        for g in gaps
    ]
    summary = (
        "No significant assessment coverage gaps detected across Course Outcomes."
        if not findings
        else f"Identified {len(findings)} deterministic coverage/alignment finding(s) for review."
    )
    return CoverageOutput(findings=findings, summary=summary).model_dump()


def mock_teaching(payload: dict[str, Any]) -> dict[str, Any]:
    cos = payload.get("cos", [])
    gaps = payload.get("gaps", [])
    suggestions: list[TeachingSuggestionItem] = []

    gap_cos = {g.get("entity") for g in gaps if g.get("entity", "").startswith("CO")}
    for co in cos:
        code = co["code"]
        lvl = int(co.get("bloom_level", 3))
        if code in gap_cos or lvl >= 4:
            suggestions.append(
                TeachingSuggestionItem(
                    co_code=code,
                    suggestion=(
                        f"Add a hands-on problem-solving tutorial or case study for {code} "
                        f"targeting Bloom L{lvl} application."
                    ),
                    activity_type="case_study" if lvl >= 4 else "lab",
                    rationale=f"Addresses coverage or higher-order Bloom alignment for {code}.",
                    confidence=0.71,
                )
            )
    if not suggestions and cos:
        c = cos[0]
        suggestions.append(
            TeachingSuggestionItem(
                co_code=c["code"],
                suggestion=f"Use a short formative quiz to reinforce {c['code']} fundamentals.",
                activity_type="quiz",
                rationale="Routine reinforcement activity.",
                confidence=0.68,
            )
        )
    return TeachingOutput(items=suggestions).model_dump()


def mock_remedial(payload: dict[str, Any]) -> dict[str, Any]:
    co_code = payload.get("co_code", "CO1")
    causes = payload.get("probable_causes", [])
    gap = payload.get("gap", 0.5)
    interventions = [
        RemedialIntervention(
            type="remedial_session",
            title=f"Focused remedial clinic for {co_code}",
            description=(
                f"Conduct a 90-minute guided problem-solving session covering the weakest "
                f"topics mapped to {co_code}, working through past exam errors step by step."
            ),
            target_group="Students scoring below 60% target",
            effort="med",
            expected_impact=f"Target closing attainment gap of {gap:.2f} levels.",
            confidence=0.78,
        ),
        RemedialIntervention(
            type="targeted_assignment",
            title=f"Graded practice set on {co_code}",
            description=(
                f"Assign 3 scaffolded practice problems matching the Bloom level of {co_code} "
                f"with peer walkthrough and rubric feedback before re-assessment."
            ),
            target_group="Students scoring between 30% and 60%",
            effort="low",
            expected_impact="Improves question-level attempt accuracy on next test.",
            confidence=0.76,
        ),
    ]
    return RemedialOutput(
        co_code=co_code,
        interventions=interventions,
        probable_causes=causes,
    ).model_dump()


def mock_material_topics(payload: dict[str, Any]) -> dict[str, Any]:
    text = payload.get("text", "")
    toks = sorted(_tokens(text))[:8]
    lvl, verb, _ = detect_bloom(text)
    return MaterialTopicsOutput(
        topics=toks or ["core concepts"],
        bloom_signals=[f"L{lvl} ({verb})"],
        related_units=[],
    ).model_dump()


MOCK_DISPATCH = {
    "co_quality": mock_co_quality,
    "co_po_map": mock_co_po_map,
    "question_co_map": mock_question_co_map,
    "coverage": mock_coverage,
    "teaching": mock_teaching,
    "remedial": mock_remedial,
    "material_topics": mock_material_topics,
}
