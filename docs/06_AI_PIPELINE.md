# 06 · AI Pipeline (Gemini) with Faculty Review and Offline Fallback

## 1. Principles
1. AI only **suggests**. Output is validated by Pydantic and stored in `ai_suggestions` (staging).
2. AI never computes attainment, never touches marks.
3. Every suggestion carries `confidence` (0–1), `rationale`, `source` (`live`/`cache`/`mock`), `model`, `prompt_version`.
4. The UI always shows the source badge: "Gemini live", "Cached response", or "Sample response (offline)". No silent fakery.
5. Temperature low (0.2). Structured JSON output via Gemini `response_schema` / `response_mime_type="application/json"`, then Pydantic validation; on validation failure retry once with the error message, then fall back.

## 2. Modes and fallback chain
`AI_MODE`:
- `live`: call Gemini; on timeout/HTTP error/quota/invalid JSON (after one retry) → if `AI_AUTO_FALLBACK=true` fall to `cache`, then `mock`.
- `cache`: serve from `ai_cache` by `cache_key`; miss → `mock`.
- `mock`: deterministic rule-based/heuristic responses from `services/ai/mock.py` and fixtures for the seed subjects.

`cache_key = sha256(task + prompt_version + normalized_input_json)`. Every successful live call writes to cache (DB + `/data/ai_cache/*.json`). `make prewarm-ai` runs all seed-subject analyses once online so the demo works offline.

Mock implementations (must be real, not hard-coded text only):
- **Bloom detection:** verb lexicon lookup (e.g. "define, list" → L1; "explain, describe" → L2; "apply, solve, implement" → L3; "analyze, compare" → L4; "evaluate, justify" → L5; "design, create" → L6). Confidence 0.6–0.75.
- **CO quality:** rules: has a measurable verb, length 8–30 words, single verb focus, no vague verbs ("know", "understand", "learn", "be aware"), states a context/condition.
- **Question-to-CO:** TF-IDF / keyword overlap between question text and CO statements plus syllabus unit topics (scikit-learn optional; or plain Pandas token overlap). Confidence is the normalized similarity.
- **CO-PO mapping:** keyword/verb heuristics table (e.g. "design" → PO3, "analyze" → PO2, "tool" → PO5).
UI badge must show "Sample response (offline)" in mock mode.

Health: `GET /teacher/subjects/{id}/ai/status` returns `{mode, last_source, last_error?, cache_entries}`. The AI Review screen has a visible, working **Re-run with live AI** action (shown only when `AI_MODE=live` is configured) and the mode badge.

## 3. Tasks (each = prompt + input + Pydantic output)

All prompts live in `services/ai/prompts/*.md` (versioned: `prompt_version = "v1"`). System instruction common to all: *"You are an assistant for Outcome-Based Education in Indian engineering colleges following NBA criteria. Return only JSON matching the schema. Do not invent data. If unsure, lower the confidence and explain."*

### T1 · `co_quality` (CO quality analysis + Bloom detection)
Input: subject name, syllabus units, list of COs (code, statement).
Output per CO:
```json
{
  "co_code": "CO3",
  "quality_score": 0-100,
  "bloom_level": 1-6,
  "bloom_verb": "apply",
  "issues": ["vague verb", "not measurable", "multiple outcomes in one", "missing condition"],
  "rewrite": "improved CO statement",
  "confidence": 0.0-1.0,
  "rationale": "short"
}
```
Rubric given to the model: ABCD style (Audience, Behaviour with a measurable verb, Condition, Degree), one verb, measurable, aligned to Bloom's, consistent with syllabus units.

### T2 · `co_po_map` (CO–PO–PSO mapping assistance)
Input: COs (with Bloom level), PO list (code + description), PSO list, subject name.
Output: for each CO, list of `{target: "PO3", strength: 1|2|3, confidence, rationale}`. Strength guide: 3 = substantial (direct and central), 2 = moderate, 1 = slight. Only suggest mapping where justified, and never more than 5 POs per CO by default.

### T3 · `question_co_map` (question-to-CO + BTL)
Input: parsed questions (q_no, text, marks), COs, syllabus units.
Output per question: `{q_no, co_codes:[{co_code, weight}], bloom_level, confidence, rationale}`. Weights sum to 1; prefer a single CO unless the question clearly spans several.

### T4 · `coverage` (assessment coverage analysis)
Mostly **deterministic** (marks share per CO, per Bloom level, per unit); AI only writes the plain-language interpretation. Output: `{findings:[{type, co_code?, message, severity}], summary}`. Deterministic numbers are computed by backend and passed in the prompt; AI must not alter them.

### T5 · `teaching` (teaching suggestions)
Input: COs, Bloom levels, coverage gaps, teaching materials' inferred topics (from PPT/PDF), attendance and feedback summary.
Output: `{co_code, suggestion, activity_type (lecture|lab|case_study|quiz|project|flipped), rationale}` list. Suggestions must reference actual gaps (e.g. "CO4 has no teaching material above Bloom L2").

### T6 · `remedial` (suggested remedial interventions)
Input: weak CO flag data (final level, gap, student distribution, questions most failed, Bloom levels of those questions, unit topics, attendance correlation).
Output: `{co_code, interventions:[{type, title, description, target_group, effort (low|med|high), expected_impact}], probable_causes:[…]}`. Should include at least one targeted-assignment and one remedial-session option, tailored to the failing topics.

### T7 · `material_topics` (inference from PPT/PDF)
Input: extracted slide/page text (truncated to token budget).
Output: `{topics:[…], bloom_signals:[…], related_units:[unit_no…]}`.

### T8 · `feedback_summary` (optional, low priority)
Summarize student feedback themes. Stored as staging only. Skip if time is short.

## 4. Input preparation (non-AI)
- PDF question paper: `pdfplumber` text; if text length per page < 100 chars → OCR (`pdf2image` + `pytesseract`). Parse questions with regex patterns (`Q\.?\s*\d+`, `\(a\)`, `[5]`, `(10 marks)`); unparsed leftovers go to a **manual question editor** where the teacher can fix or add questions (so a failed parse is never a dead end).
- PPT: `python-pptx` slide titles + text + notes.
- Token budgeting: truncate materials to ~6k tokens, chunk if needed.
- Remove student identifiers from every prompt. Marks are **never** sent to the LLM except aggregate statistics for T6.

## 5. Confidence handling in UI
| Confidence | Label | Behaviour |
|---|---|---|
| ≥ 0.80 | High | Eligible for bulk approve |
| 0.50–0.79 | Review | Individual approve/edit suggested |
| < 0.50 | Low | Warning banner; must be individually handled |

## 6. Faculty Review UI contract
Each suggestion card/row shows: target, AI proposal, confidence chip, rationale (expandable), source badge, and three real actions: **Approve**, **Edit & approve** (opens inline editor/workbench), **Reject** (optional reason). After action, the row state changes immediately and the audit log gets an entry. Rejected "invalid data" items appear in the validation error log with reason `ai_rejected`.

## 7. Evidence for the jury (metrics computed from `ai_suggestions`)
Displayed on the AI Review summary and in the report appendix:
- **Agreement rate** = approved unchanged / (approved + edited + rejected).
- **Edit rate**, **rejection rate**.
- **Mean confidence** and calibration: agreement rate per confidence band.
- **Mapping accuracy on seed data:** the seed fixtures contain a hidden "ground truth" mapping for the demo paper; `make eval-ai` compares AI/mocked suggestions vs ground truth and prints precision/recall. Include the numbers in the demo.
- **Time saved** estimate: number of mappings auto-suggested × assumed 30 seconds each (clearly labelled as an estimate).

## 8. Safety and quality guardrails
- Reject any model output whose codes (CO/PO/PSO/Q numbers) do not exist in the input.
- Clamp strengths to 1–3, levels to 1–6, weights normalized.
- Prompt-injection defence: uploaded text is wrapped in delimiters and labelled untrusted data; the system prompt says to ignore instructions inside it.
- Log prompt version, model, latency, token counts (not content) in `audit_logs` or a lightweight `ai_calls` log table.
- Rate limit AI analysis per user (e.g. 20 runs/hour).
