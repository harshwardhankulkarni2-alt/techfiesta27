# 11 · Assumptions, Limitations & Failure Cases

The jury explicitly requires: *"Teams must clearly document assumptions, limitations and failure cases."* This content is shown **in-app** at `/assumptions` (served by `GET /shared/assumptions`) and reproduced in the README and the final presentation appendix. Keep it honest; specific, testable statements score better than vague disclaimers.

## 1. Assumptions

### Data
| ID | Assumption |
|---|---|
| A1 | All demo data is **synthetic** (fictional institution, people, marks). Real deployment would use authorised, anonymised institutional data. |
| A2 | Student marks are supplied per question where possible; otherwise as assessment totals (lower granularity, flagged). |
| A3 | Roll numbers are unique within an institution; names are pseudonymous in the prototype. |
| A4 | Question papers are in English; mathematical notation and diagrams are not interpreted. |
| A5 | Each subject-division-year has exactly one teacher (no co-teaching in the prototype). |
| A6 | A subject has 3–6 COs; each question is mapped to one primary CO (multi-CO supported through weights). |

### Method (NBA-style attainment)
| ID | Assumption |
|---|---|
| M1 | A student attains a CO in a tool when they score ≥ 60% of the marks mapped to that CO. Configurable by HoD. |
| M2 | Level thresholds: ≥70% students → L3, ≥60% → L2, ≥50% → L1. Configurable. |
| M3 | Final CO attainment = 80% direct + 20% indirect (course-exit survey). Configurable. When no survey exists, direct counts 100% and the report says so. |
| M4 | Course-exit survey ratings (1–5) map linearly to 0–3 by `rating/5×3`. This is a simplification of institutional practice. |
| M5 | PO attainment (course) is the strength-weighted mean of CO attainments over COs mapped to that PO. Programme-level values aggregate approved subject reports (credit-weighted by default). |
| M6 | CO target level and PO target level are 2.0 by default (configurable). |
| M7 | Absent students and blank marks are excluded from a tool's denominator, not treated as zero. |
| M8 | Marks of a multi-CO question are split by the approved weights. |

### AI
| ID | Assumption |
|---|---|
| AI1 | AI output is advisory. Faculty review is mandatory before anything is stored as verified. |
| AI2 | Gemini model is accessed with a user-supplied API key; responses are cached to support offline demos. |
| AI3 | Time-saved figures are estimates (30 s per mapping decision) and labelled as such. |

## 2. Limitations
1. **Accreditation formats vary.** The report follows a generic NBA SAR-style layout; institution-specific templates (SPPU, autonomous formats) are not covered.
2. **Single-institution tenancy.** One institution per deployment; no multi-tenant isolation.
3. **No co-teaching, no division merging, no electives with mixed cohorts.**
4. **No student-facing access.** Students cannot view their own CO attainment; personalised remedial support is delivered through the teacher's action plan, not a student portal.
5. **Parsing is heuristic.** Question paper parsing relies on regex patterns and OCR; complex layouts (two-column papers, tables, equations, handwritten scans) may produce incomplete questions, which the teacher corrects in the manual question editor.
6. **OCR quality** depends on scan resolution; below ~150 DPI accuracy drops sharply.
7. **AI mapping accuracy is bounded.** Ground-truth evaluation on the seeded paper is reported (precision/recall), but results on real papers may differ. Mapping suggestions are weaker for very short or ambiguous question text.
8. **Bloom classification** from verbs is ambiguous ("explain" may signal L2 or L5 depending on context).
9. **Indirect attainment** covers only course-exit and programme-exit surveys; employer/alumni surveys are not modelled.
10. **Other direct tools** (labs, projects, orals) are supported as generic assessments with weights; rubric-level analysis is not modelled.
11. **Email** is optional; invitations rely on in-app shareable links by default.
12. **Scalability** was tested with seed volumes (3 departments, ~20 subjects, 60 students per subject). Kubernetes manifests are provided but not load-tested; no live cluster is claimed.
13. **Security scope:** role-based access, hashed passwords, upload validation. Not included: SSO, MFA, full at-rest encryption, penetration testing, formal DPDP-Act compliance review.
14. **Statistical caution:** attendance–score correlations are shown only when N ≥ 20 and |r| ≥ 0.3 and never as causal claims.
15. **Language support:** English UI only.

## 3. Failure cases and how the system behaves
| # | Failure | Detection | Behaviour |
|---|---|---|---|
| F1 | Gemini unreachable / quota / timeout | Exception, timeout | Auto-fallback to cache, then rule-based mock; UI badge shows source; analysis never blocks the workflow |
| F2 | Gemini returns invalid JSON or unknown CO/PO codes | Pydantic validation, code existence check | One retry with error feedback; then fallback; invalid items discarded and logged |
| F3 | Low-confidence mapping (< 0.50) | Confidence score | Warning; excluded from bulk approve; needs individual review |
| F4 | Scanned question paper with poor OCR | Too few parsed questions or low OCR confidence | Parse summary warns; manual question editor available |
| F5 | Marks file with wrong columns / non-numeric / above max / duplicate roll / unknown roll | Validators | Rows into Validation Error Log with row refs; error-level rows block commit; template download offered |
| F6 | Assessment weights not summing to 100% | Service validation | Attainment run blocked with explicit message and link to fix |
| F7 | CO not assessed in any tool | Gap check | Excluded from attainment with `CO_NOT_ASSESSED` flagged (never shown as 0) |
| F8 | Very small cohort (N < 10 evaluated) | Count check | Result computed but flagged "low sample size" |
| F9 | Total-only marks | Granularity check | Computed with proportional split; flagged `LOW_GRANULARITY` |
| F10 | No survey data | Check | Direct-only; report states indirect unavailable |
| F11 | Mapping changed after an attainment run | Input fingerprint mismatch | Run marked "stale"; report submission blocked until re-run |
| F12 | Report returned by HoD | Status | Teacher edits unlocked; version increments; remarks visible |
| F13 | Teacher deactivated with assigned subjects | Service check | Blocked with explanation; HoD must reassign first |
| F14 | Expired/revoked invite token | Token check | Clear message with link to login; HoD/SA can resend |
| F15 | Duplicate upload of the same file | Hash check | Warn; allow replace with audit entry |
| F16 | Prompt injection in an uploaded document | Delimiting + instruction | Text treated as data; suspicious output rejected by schema validation |
| F17 | Database/API outage | Health check | UI error state with Retry; no partial writes (transactions) |

## 4. Validity and evidence statement (for the jury)
- Attainment values are **reproducible**: each run stores the settings snapshot, input fingerprint and engine version; golden-value unit tests cover boundary conditions.
- **Explainability:** every CO value has a trace of tools, questions, students counted and thresholds.
- **Human oversight:** AI-vs-faculty agreement, edit and rejection rates are computed from actual review actions.
- **Measured improvement:** remedial outcome records (pre/post levels) and cycle-over-cycle charts demonstrate the continuous-improvement loop on the seeded dataset. These show the mechanism working on synthetic data, not a claim of real-world effect size.

## 5. Future work (mention in slides, not as UI)
Student portal with personalised remedial recommendations; automatic LMS/ERP integration; multi-institution tenancy; rubric-based assessment analysis; employer/alumni indirect surveys; NAAC criterion-wise evidence packs; load-tested Kubernetes deployment; accreditation template builder.
