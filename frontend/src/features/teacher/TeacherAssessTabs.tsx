import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Pencil, Plus, Trash2, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiRequest, ApiError } from "../../api/client";
import {
  Button,
  EmptyState,
  Field,
  INPUT_CLS,
  Modal,
  StatusBadge,
  useToast,
} from "../../components/ui/primitives";

interface Assessment {
  id: string;
  name: string;
  type: string;
  max_marks: string | number;
  weight: string | number;
  status: string;
  question_count: number;
}

interface QuestionRow {
  id?: string;
  q_no: string;
  text: string;
  max_marks: number;
  bloom_level: number | null;
  co_links: Array<{ course_outcome_id: string; weight: number }>;
}

export function WorkspaceAssessmentsTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["teacher-assessments", subjectId],
    queryFn: () => apiRequest<Assessment[]>(`/teacher/subjects/${subjectId}/assessments`),
  });

  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    name: "",
    type: "internal",
    max_marks: "30",
    weight: "0.3",
  });

  const [editing, setEditing] = useState<Assessment | null>(null);
  const [editForm, setEditForm] = useState({
    name: "",
    type: "internal",
    max_marks: "30",
    weight: "0.3",
  });
  const [savingEdit, setSavingEdit] = useState(false);

  const openEdit = (a: Assessment) => {
    setEditing(a);
    setEditForm({
      name: a.name,
      type: a.type,
      max_marks: String(Number(a.max_marks)),
      weight: String(Number(a.weight)),
    });
  };

  const saveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    setSavingEdit(true);
    try {
      await apiRequest<Assessment>(`/teacher/subjects/${subjectId}/assessments/${editing.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editForm.name,
          type: editForm.type,
          max_marks: Number(editForm.max_marks),
          weight: Number(editForm.weight),
        }),
      });
      setEditing(null);
      await qc.invalidateQueries({ queryKey: ["teacher-assessments", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-attainment", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-report", subjectId] });
      pushToast("Assessment updated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not update assessment.", "error");
    } finally {
      setSavingEdit(false);
    }
  };

  const create = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const created = await apiRequest<Assessment>(`/teacher/subjects/${subjectId}/assessments`, {
        method: "POST",
        body: JSON.stringify({
          name: form.name,
          type: form.type,
          max_marks: Number(form.max_marks),
          weight: Number(form.weight),
        }),
      });
      setOpen(false);
      setForm({ name: "", type: "internal", max_marks: "30", weight: "0.3" });
      await qc.invalidateQueries({ queryKey: ["teacher-assessments", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      pushToast("Assessment created.");
      navigate(`/teacher/subjects/${subjectId}/assessments/${created.id}`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not create assessment.", "error");
    }
  };

  const totalWeight = (query.data ?? []).reduce((acc, a) => acc + Number(a.weight), 0);
  const weightOk = Math.abs(totalWeight - 1.0) <= 0.01;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-[13px] flex items-center gap-2">
          <span className="text-ink-soft">Total weight:</span>
          <span
            className={`font-mono font-semibold ${weightOk ? "text-ok" : "text-bad"}`}
          >
            {(totalWeight * 100).toFixed(0)}%
          </span>
          {!weightOk && (query.data?.length ?? 0) > 0 && (
            <span className="text-[12px] text-bad">(must sum to 100% before running attainment)</span>
          )}
        </div>
        <Button onClick={() => setOpen(true)}>
          <Plus className="w-4 h-4" /> Add assessment
        </Button>
      </div>

      {!query.data?.length ? (
        <EmptyState
          title="No assessments configured"
          description="Add In-Sem and End-Sem exams (weights summing to 100%)."
          action={<Button onClick={() => setOpen(true)}>Add assessment</Button>}
        />
      ) : (
        <div className="border border-rule rounded overflow-x-auto bg-surface">
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Assessment</th>
                <th className="w-28">Type</th>
                <th className="w-24">Max Marks</th>
                <th className="w-24">Weight</th>
                <th className="w-24">Questions</th>
                <th className="w-28">Status</th>
                <th className="w-20">Action</th>
              </tr>
            </thead>
            <tbody>
              {query.data.map((a) => (
                <tr
                  key={a.id}
                  onClick={() => navigate(`/teacher/subjects/${subjectId}/assessments/${a.id}`)}
                  className="cursor-pointer"
                >
                  <td className="font-medium text-navy">{a.name}</td>
                  <td className="font-mono text-[12px]">{a.type}</td>
                  <td className="font-mono tabular-nums">{a.max_marks}</td>
                  <td className="font-mono tabular-nums">{(Number(a.weight) * 100).toFixed(0)}%</td>
                  <td className="font-mono tabular-nums">{a.question_count}</td>
                  <td>
                    <StatusBadge status={a.status} />
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      aria-label={`Edit ${a.name}`}
                      title="Edit assessment"
                      onClick={() => openEdit(a)}
                      className="inline-flex items-center gap-1 px-2 py-1 text-[12px] font-medium text-ink-soft hover:text-navy border border-transparent hover:border-rule rounded"
                    >
                      <Pencil className="w-3.5 h-3.5" /> Edit
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={open} title="Add assessment" onClose={() => setOpen(false)}>
        <form onSubmit={(e) => void create(e)} className="space-y-4">
          <Field label="Name">
            <input
              required
              className={INPUT_CLS}
              value={form.name}
              onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="In-Sem Exam"
            />
          </Field>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Type">
              <select
                className={INPUT_CLS}
                value={form.type}
                onChange={(e) => setForm((p) => ({ ...p, type: e.target.value }))}
              >
                <option value="internal">In-Sem (Internal)</option>
                <option value="end_sem">End-Sem</option>
                <option value="assignment">Assignment</option>
                <option value="practical">Practical</option>
                <option value="oral">Oral</option>
                <option value="project">Project</option>
              </select>
            </Field>
            <Field label="Max marks">
              <input
                required
                type="number"
                step="any"
                min="1"
                max="500"
                className={INPUT_CLS}
                value={form.max_marks}
                onChange={(e) => setForm((p) => ({ ...p, max_marks: e.target.value }))}
              />
            </Field>
            <Field label="Weight (0–1)">
              <input
                required
                type="number"
                step="0.01"
                min="0.01"
                max="1"
                className={INPUT_CLS}
                value={form.weight}
                onChange={(e) => setForm((p) => ({ ...p, weight: e.target.value }))}
              />
            </Field>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Create</Button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(editing)} title="Edit assessment" onClose={() => setEditing(null)}>
        <form onSubmit={(e) => void saveEdit(e)} className="space-y-4">
          <Field label="Name">
            <input
              required
              className={INPUT_CLS}
              value={editForm.name}
              onChange={(e) => setEditForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="In-Sem Exam"
            />
          </Field>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Type">
              <select
                className={INPUT_CLS}
                value={editForm.type}
                onChange={(e) => setEditForm((p) => ({ ...p, type: e.target.value }))}
              >
                <option value="internal">In-Sem (Internal)</option>
                <option value="end_sem">End-Sem</option>
                <option value="assignment">Assignment</option>
                <option value="practical">Practical</option>
                <option value="oral">Oral</option>
                <option value="project">Project</option>
              </select>
            </Field>
            <Field label="Max marks">
              <input
                required
                type="number"
                step="any"
                min="1"
                max="500"
                className={INPUT_CLS}
                value={editForm.max_marks}
                onChange={(e) => setEditForm((p) => ({ ...p, max_marks: e.target.value }))}
              />
            </Field>
            <Field label="Weight (0–1)">
              <input
                required
                type="number"
                step="0.01"
                min="0.01"
                max="1"
                className={INPUT_CLS}
                value={editForm.weight}
                onChange={(e) => setEditForm((p) => ({ ...p, weight: e.target.value }))}
              />
            </Field>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEditing(null)}>
              Cancel
            </Button>
            <Button type="submit" loading={savingEdit}>
              Save changes
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export function WorkspaceAssessmentDetailTab() {
  const { subjectId, assessmentId } = useParams<{ subjectId: string; assessmentId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const [subTab, setSubTab] = useState<"questions" | "marks">("questions");
  const [draftQs, setDraftQs] = useState<QuestionRow[] | null>(null);
  const [savingQs, setSavingQs] = useState(false);
  const [mappingAi, setMappingAi] = useState(false);
  const [committing, setCommitting] = useState(false);

  const cosQuery = useQuery({
    queryKey: ["teacher-cos", subjectId],
    queryFn: () =>
      apiRequest<Array<{ id: string; code: string; statement: string }>>(
        `/teacher/subjects/${subjectId}/cos`,
      ),
  });
  const qsQuery = useQuery({
    queryKey: ["teacher-questions", assessmentId],
    queryFn: () => apiRequest<QuestionRow[]>(`/teacher/assessments/${assessmentId}/questions`),
    enabled: Boolean(assessmentId),
  });
  const previewQuery = useQuery({
    queryKey: ["teacher-marks-preview", assessmentId],
    queryFn: () =>
      apiRequest<{
        batch_id: string | null;
        filename?: string;
        granularity?: string;
        can_commit: boolean;
        rows: Array<{ roll_no: string; is_absent: boolean; scores: Record<string, number | null> }>;
        errors: Array<{
          id: string;
          row_ref: string;
          error_code: string;
          message: string;
          severity: "error" | "warning";
          resolved: boolean;
        }>;
      }>(`/teacher/assessments/${assessmentId}/marks-preview`),
    enabled: Boolean(assessmentId),
  });

  const questions = draftQs ?? qsQuery.data ?? [];
  const cos = cosQuery.data ?? [];

  const saveQuestions = async () => {
    setSavingQs(true);
    try {
      await apiRequest(`/teacher/assessments/${assessmentId}/questions`, {
        method: "PUT",
        body: JSON.stringify(
          questions.map((q) => ({
            q_no: q.q_no,
            text: q.text,
            max_marks: Number(q.max_marks),
            bloom_level: q.bloom_level ? Number(q.bloom_level) : null,
            co_links: q.co_links,
          })),
        ),
      });
      setDraftQs(null);
      await qc.invalidateQueries({ queryKey: ["teacher-questions", assessmentId] });
      await qc.invalidateQueries({ queryKey: ["teacher-assessments", subjectId] });
      pushToast("Questions saved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save questions.", "error");
    } finally {
      setSavingQs(false);
    }
  };

  const mapQuestionsAi = async () => {
    setMappingAi(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/ai/analyze`, {
        method: "POST",
        body: JSON.stringify({ tasks: ["question_co_map"], assessment_id: assessmentId }),
      });
      await qc.invalidateQueries({ queryKey: ["teacher-ai-suggestions", subjectId] });
      pushToast("Question-to-CO AI suggestions staged for review.");
      navigate(`/teacher/subjects/${subjectId}/review`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "AI mapping failed.", "error");
    } finally {
      setMappingAi(false);
    }
  };

  const uploadPaper = async (file: File) => {
    const fd = new FormData();
    fd.append("kind", "question_paper");
    fd.append("file", file);
    try {
      const resp = await apiRequest<{
        parsed_summary?: {
          questions?: Array<{ q_no: string; text: string; max_marks: number; bloom_level?: number }>;
          questions_found?: number;
        };
      }>(`/teacher/subjects/${subjectId}/uploads`, { method: "POST", body: fd });
      const parsed = resp.parsed_summary?.questions ?? [];
      if (parsed.length) {
        setDraftQs(
          parsed.map((p) => ({
            q_no: p.q_no,
            text: p.text,
            max_marks: p.max_marks,
            bloom_level: p.bloom_level ?? 3,
            co_links: [],
          })),
        );
        pushToast(`Parsed ${parsed.length} question(s). Review and click Save questions.`);
      } else {
        pushToast("No questions matched automatically; add them in the editor below.", "error");
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Paper parse failed.", "error");
    }
  };

  const uploadMarks = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const resp = await apiRequest<{ error_count: number }>(
        `/teacher/assessments/${assessmentId}/marks`,
        { method: "POST", body: fd },
      );
      await qc.invalidateQueries({ queryKey: ["teacher-marks-preview", assessmentId] });
      await qc.invalidateQueries({ queryKey: ["teacher-validation-log"] });
      if (resp.error_count > 0) {
        pushToast(`${resp.error_count} validation error(s) found. Commit is blocked.`, "error");
      } else {
        pushToast("Marks parsed cleanly. Review preview and click Commit marks.");
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Marks upload failed.", "error");
    }
  };

  const commitMarks = async () => {
    setCommitting(true);
    try {
      const resp = await apiRequest<{ committed_cells: number }>(
        `/teacher/assessments/${assessmentId}/marks/commit`,
        { method: "POST" },
      );
      await qc.invalidateQueries({ queryKey: ["teacher-marks-preview", assessmentId] });
      await qc.invalidateQueries({ queryKey: ["teacher-assessments", subjectId] });
      pushToast(`Committed ${resp.committed_cells} marks cells.`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Commit failed.", "error");
    } finally {
      setCommitting(false);
    }
  };

  const preview = previewQuery.data;
  const unresolvedErrors = (preview?.errors ?? []).filter(
    (e) => e.severity === "error" && !e.resolved,
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <Link
          to={`/teacher/subjects/${subjectId}/assessments`}
          className="text-[12px] text-maroon underline underline-offset-4"
        >
          ← All assessments
        </Link>
        <div className="flex gap-1 border border-rule rounded bg-surface p-0.5">
          {(["questions", "marks"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setSubTab(t)}
              className={`px-3 py-1 text-[12px] font-medium rounded-sm ${
                subTab === t ? "bg-navy text-white" : "text-ink-soft hover:text-navy"
              }`}
            >
              {t === "questions" ? "Questions & Paper" : "Marks Upload & Commit"}
            </button>
          ))}
        </div>
      </div>

      {subTab === "questions" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                onClick={() =>
                  setDraftQs([
                    ...questions,
                    {
                      q_no: `Q${questions.length + 1}`,
                      text: "",
                      max_marks: 5,
                      bloom_level: 3,
                      co_links: cos[0] ? [{ course_outcome_id: cos[0].id, weight: 1 }] : [],
                    },
                  ])
                }
              >
                <Plus className="w-4 h-4" /> Add question
              </Button>
              <label className="inline-flex items-center gap-1.5 h-9 px-3 text-[13px] font-medium border border-rule-strong rounded bg-surface hover:bg-surface-hover cursor-pointer">
                <Upload className="w-4 h-4" /> Upload paper (PDF/Image/XLSX)
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,.xlsx,.csv"
                  className="sr-only"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void uploadPaper(f);
                    e.currentTarget.value = "";
                  }}
                />
              </label>
            </div>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                loading={mappingAi}
                onClick={() => void mapQuestionsAi()}
              >
                Map questions (AI)
              </Button>
              <Button loading={savingQs} onClick={() => void saveQuestions()}>
                Save questions
              </Button>
            </div>
          </div>

          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table table-fixed min-w-[760px]">
              <thead>
                <tr>
                  <th className="w-[88px] !px-2.5">Q No.</th>
                  <th className="!px-2.5">Question Text</th>
                  <th className="w-[88px] !px-2.5">Max</th>
                  <th className="w-[104px] !px-2.5">Bloom</th>
                  <th className="w-[120px] !px-2.5">Primary CO</th>
                  <th className="w-[44px] !px-1"></th>
                </tr>
              </thead>
              <tbody>
                {questions.map((q, idx) => (
                  <tr key={idx}>
                    <td className="!px-2.5 !py-2.5 align-middle">
                      <input
                        className={`${INPUT_CLS} !px-2 font-mono text-center`}
                        value={q.q_no}
                        onChange={(e) =>
                          setDraftQs(
                            questions.map((r, i) => (i === idx ? { ...r, q_no: e.target.value } : r)),
                          )
                        }
                      />
                    </td>
                    <td className="!px-2.5 !py-2.5 align-middle">
                      <input
                        className={`${INPUT_CLS} !px-2.5`}
                        value={q.text}
                        onChange={(e) =>
                          setDraftQs(
                            questions.map((r, i) => (i === idx ? { ...r, text: e.target.value } : r)),
                          )
                        }
                      />
                    </td>
                    <td className="!px-2.5 !py-2.5 align-middle">
                      <input
                        type="number"
                        min={0.5}
                        step={0.5}
                        className={`${INPUT_CLS} !px-2 font-mono tabular-nums text-center`}
                        value={q.max_marks}
                        onChange={(e) =>
                          setDraftQs(
                            questions.map((r, i) =>
                              i === idx ? { ...r, max_marks: Number(e.target.value) } : r,
                            ),
                          )
                        }
                      />
                    </td>
                    <td className="!px-2.5 !py-2.5 align-middle">
                      <select
                        className={`${INPUT_CLS} !px-2 font-mono`}
                        value={q.bloom_level ?? 3}
                        onChange={(e) =>
                          setDraftQs(
                            questions.map((r, i) =>
                              i === idx ? { ...r, bloom_level: Number(e.target.value) } : r,
                            ),
                          )
                        }
                      >
                        {[1, 2, 3, 4, 5, 6].map((l) => (
                          <option key={l} value={l}>
                            L{l}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="!px-2.5 !py-2.5 align-middle">
                      <select
                        className={`${INPUT_CLS} !px-2 font-mono`}
                        value={q.co_links[0]?.course_outcome_id ?? ""}
                        onChange={(e) => {
                          const cid = e.target.value;
                          setDraftQs(
                            questions.map((r, i) =>
                              i === idx
                                ? { ...r, co_links: cid ? [{ course_outcome_id: cid, weight: 1 }] : [] }
                                : r,
                            ),
                          );
                        }}
                      >
                        <option value="">Unmapped</option>
                        {cos.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.code}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="!px-1 !py-2.5 align-middle text-center">
                      <button
                        type="button"
                        aria-label="Remove question"
                        onClick={() => setDraftQs(questions.filter((_, i) => i !== idx))}
                        className="p-2 text-ink-faint hover:text-bad"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <a
                href="/api/v1/templates/marks.xlsx"
                className="text-[12px] text-navy underline underline-offset-4 inline-flex items-center gap-1"
              >
                <Download className="w-3.5 h-3.5" /> Marks template (.xlsx)
              </a>
              <label className="inline-flex items-center gap-1.5 h-9 px-3.5 text-[13px] font-medium bg-navy text-white rounded cursor-pointer hover:bg-navy-soft">
                <Upload className="w-4 h-4" /> Upload marks
                <input
                  type="file"
                  accept=".xlsx,.csv"
                  className="sr-only"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void uploadMarks(f);
                    e.currentTarget.value = "";
                  }}
                />
              </label>
            </div>
            <div className="flex items-center gap-3">
              {unresolvedErrors.length > 0 && (
                <Link
                  to="/teacher/validation"
                  className="text-[12px] text-bad underline underline-offset-4"
                >
                  {unresolvedErrors.length} error(s) block commit — View log
                </Link>
              )}
              <Button
                loading={committing}
                disabled={!preview?.can_commit}
                onClick={() => void commitMarks()}
              >
                Commit marks
              </Button>
            </div>
          </div>

          {(preview?.errors ?? []).length > 0 && (
            <div className="bg-[#fdf4f4] border border-bad/40 rounded p-4 space-y-1.5">
              <div className="text-[12px] font-semibold text-bad">Validation findings</div>
              {preview?.errors.map((e) => (
                <div key={e.id} className="text-[12px] text-ink">
                  <span className="font-mono font-medium">{e.row_ref}</span> ·{" "}
                  <span className="font-mono text-[11px]">{e.error_code}</span>: {e.message}
                </div>
              ))}
            </div>
          )}

          {preview?.rows && preview.rows.length > 0 && (
            <div className="border border-rule rounded overflow-x-auto bg-surface">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th>Roll No.</th>
                    <th>Absent</th>
                    {Object.keys(preview.rows[0].scores).map((col) => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.rows.slice(0, 30).map((r) => (
                    <tr key={r.roll_no}>
                      <td className="font-mono font-medium text-navy">{r.roll_no}</td>
                      <td>{r.is_absent ? "Yes" : "No"}</td>
                      {Object.keys(preview.rows[0].scores).map((col) => (
                        <td key={col} className="font-mono tabular-nums">
                          {r.scores[col] ?? "—"}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

