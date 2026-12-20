import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiRequest, ApiError, getStoredToken } from "../../api/client";
import {
  CoAttainmentBarChart,
  ConfidenceChip,
  LevelCell,
  PoRadarChart,
  SourceBadge,
} from "../../components/ui/AcademicWidgets";
import {
  Button,
  Drawer,
  EmptyState,
  Field,
  INPUT_CLS,
  Modal,
  StatusBadge,
  TEXTAREA_CLS,
  useToast,
} from "../../components/ui/primitives";

// ── AI Review Tab (Faculty Review Gate) ──
export function WorkspaceReviewTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const [kindFilter, setKindFilter] = useState("");
  const [editItem, setEditItem] = useState<{
    id: string;
    kind: string;
    payload: Record<string, unknown>;
  } | null>(null);
  const [editText, setEditText] = useState("");

  const query = useQuery({
    queryKey: ["teacher-ai-suggestions", subjectId, kindFilter],
    queryFn: () => {
      const qs = kindFilter ? `?kind=${kindFilter}` : "";
      return apiRequest<{
        items: Array<{
          id: string;
          kind: string;
          confidence: number;
          rationale: string;
          source: string;
          review_status: string;
          payload: Record<string, unknown>;
        }>;
        metrics: {
          total: number;
          pending: number;
          approved: number;
          edited: number;
          rejected: number;
          agreement_rate: number | null;
          estimated_minutes_saved: number;
        };
      }>(`/teacher/subjects/${subjectId}/ai/suggestions${qs}`);
    },
  });

  const invalidate = async () => {
    await qc.invalidateQueries({ queryKey: ["teacher-ai-suggestions", subjectId] });
    await qc.invalidateQueries({ queryKey: ["teacher-cos", subjectId] });
    await qc.invalidateQueries({ queryKey: ["teacher-mapping", subjectId] });
    await qc.invalidateQueries({ queryKey: ["teacher-remedial", subjectId] });
    await qc.invalidateQueries({ queryKey: ["teacher-report", subjectId] });
    await qc.invalidateQueries({ queryKey: ["teacher-review-queue"] });
  };

  const approve = async (id: string) => {
    try {
      await apiRequest(`/teacher/ai/suggestions/${id}/approve`, { method: "POST" });
      await invalidate();
      pushToast("Approved and promoted to verified OBE database.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Approve failed.", "error");
    }
  };

  const reject = async (id: string) => {
    try {
      await apiRequest(`/teacher/ai/suggestions/${id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected during faculty review" }),
      });
      await invalidate();
      pushToast("Suggestion rejected and logged.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Reject failed.", "error");
    }
  };

  const bulkApprove = async () => {
    const eligible = (query.data?.items ?? [])
      .filter((s) => s.review_status === "pending" && s.confidence >= 0.8)
      .map((s) => s.id);
    if (!eligible.length) {
      pushToast("No pending suggestions with confidence ≥ 80%.", "error");
      return;
    }
    try {
      await apiRequest("/teacher/ai/suggestions/bulk-approve", {
        method: "POST",
        body: JSON.stringify({ ids: eligible }),
      });
      await invalidate();
      pushToast(`Bulk approved ${eligible.length} high-confidence suggestion(s).`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Bulk approve failed.", "error");
    }
  };

  const submitEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!editItem) return;
    try {
      const updatedPayload = { ...editItem.payload, rewrite: editText };
      await apiRequest(`/teacher/ai/suggestions/${editItem.id}/edit-approve`, {
        method: "POST",
        body: JSON.stringify({ final_payload: updatedPayload }),
      });
      setEditItem(null);
      await invalidate();
      pushToast("Edited suggestion approved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Edit-approve failed.", "error");
    }
  };

  const m = query.data?.metrics;

  return (
    <div className="space-y-5">
      {m && (
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          <div className="bg-surface border border-rule rounded p-3.5">
            <div className="label-caps">Pending</div>
            <div className="font-serif text-[22px] font-semibold text-navy tabular-nums">
              {m.pending}
            </div>
          </div>
          <div className="bg-surface border border-rule rounded p-3.5">
            <div className="label-caps">Approved</div>
            <div className="font-serif text-[22px] font-semibold text-ok tabular-nums">
              {m.approved}
            </div>
          </div>
          <div className="bg-surface border border-rule rounded p-3.5">
            <div className="label-caps">Edited</div>
            <div className="font-serif text-[22px] font-semibold text-info tabular-nums">
              {m.edited}
            </div>
          </div>
          <div className="bg-surface border border-rule rounded p-3.5">
            <div className="label-caps">Agreement Rate</div>
            <div className="font-serif text-[22px] font-semibold text-navy tabular-nums">
              {m.agreement_rate !== null ? `${(m.agreement_rate * 100).toFixed(0)}%` : "—"}
            </div>
          </div>
          <div className="bg-surface border border-rule rounded p-3.5">
            <div className="label-caps">Est. Time Saved</div>
            <div className="font-serif text-[22px] font-semibold text-navy tabular-nums">
              {m.estimated_minutes_saved}m
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <select
          className={`${INPUT_CLS} max-w-[220px]`}
          value={kindFilter}
          onChange={(e) => setKindFilter(e.target.value)}
        >
          <option value="">All suggestion types</option>
          <option value="co_quality">CO Quality</option>
          <option value="co_po_map">CO–PO Mapping</option>
          <option value="co_pso_map">CO–PSO Mapping</option>
          <option value="question_co_map">Question–CO Map</option>
          <option value="coverage">Coverage</option>
          <option value="teaching">Teaching</option>
          <option value="remedial">Remedial</option>
        </select>
        <Button variant="secondary" onClick={() => void bulkApprove()}>
          Bulk approve ≥ 80%
        </Button>
      </div>

      {!(query.data?.items.length ?? 0) ? (
        <EmptyState
          title="No AI suggestions staged"
          description="Run CO quality, mapping, or question analysis from their respective tabs."
        />
      ) : (
        <div className="space-y-3">
          {query.data?.items.map((s) => (
            <div key={s.id} className="bg-surface border border-rule rounded p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[12px] font-semibold text-navy">{s.kind}</span>
                  <ConfidenceChip confidence={s.confidence} />
                  <SourceBadge source={s.source} />
                  <StatusBadge status={s.review_status} />
                </div>
                {s.review_status === "pending" && (
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => void approve(s.id)}>
                      Approve
                    </Button>
                    {s.kind === "co_quality" && (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setEditItem(s);
                          setEditText(String(s.payload.rewrite ?? ""));
                        }}
                      >
                        Edit &amp; approve
                      </Button>
                    )}
                    <Button size="sm" variant="danger" onClick={() => void reject(s.id)}>
                      Reject
                    </Button>
                  </div>
                )}
              </div>

              {s.kind === "co_quality" && (
                <div className="text-[13px] space-y-1">
                  <div>
                    <span className="font-mono font-medium">{String(s.payload.co_code)}</span> ·
                    Score <span className="font-mono">{String(s.payload.quality_score)}/100</span> ·
                    Bloom <span className="font-mono">L{String(s.payload.bloom_level)}</span>
                  </div>
                  <div className="text-ink-soft">
                    Rewrite: <span className="text-ink">{String(s.payload.rewrite)}</span>
                  </div>
                </div>
              )}
              {(s.kind === "co_po_map" || s.kind === "co_pso_map") && (
                <div className="text-[13px] font-mono">
                  {String(s.payload.co_code)} → {String(s.payload.target)} (strength{" "}
                  {String(s.payload.strength)})
                </div>
              )}
              {s.kind === "remedial" && (
                <div className="text-[13px]">
                  <span className="font-medium">{String(s.payload.title)}</span> —{" "}
                  <span className="text-ink-soft">{String(s.payload.description)}</span>
                </div>
              )}
              <div className="text-[12px] text-ink-faint">{s.rationale}</div>
            </div>
          ))}
        </div>
      )}

      <Modal open={Boolean(editItem)} title="Edit CO Rewrite & Approve" onClose={() => setEditItem(null)}>
        <form onSubmit={(e) => void submitEdit(e)} className="space-y-4">
          <Field label="Final CO statement">
            <textarea
              required
              rows={3}
              className={TEXTAREA_CLS}
              value={editText}
              onChange={(e) => setEditText(e.target.value)}
            />
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEditItem(null)}>
              Cancel
            </Button>
            <Button type="submit">Approve edited statement</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

// ── Coverage & Gaps Tab ──
export function WorkspaceCoverageTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [generating, setGenerating] = useState(false);

  const gapsQuery = useQuery({
    queryKey: ["teacher-gaps", subjectId],
    queryFn: () =>
      apiRequest<Array<{ code: string; severity: string; entity: string; message: string }>>(
        `/teacher/subjects/${subjectId}/gaps`,
      ),
  });

  const genTeaching = async () => {
    setGenerating(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/ai/analyze`, {
        method: "POST",
        body: JSON.stringify({ tasks: ["coverage", "teaching"] }),
      });
      await qc.invalidateQueries({ queryKey: ["teacher-ai-suggestions", subjectId] });
      pushToast("Coverage & teaching suggestions staged in AI Review.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Failed to generate suggestions.", "error");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] text-ink-soft">
          Rule-based gap and alignment checks computed directly from verified mappings, assessments,
          and marks.
        </p>
        <Button variant="secondary" loading={generating} onClick={() => void genTeaching()}>
          Generate teaching suggestions (AI)
        </Button>
      </div>

      {!gapsQuery.data?.length ? (
        <EmptyState
          title="No gaps detected"
          description="All defined Course Outcomes are assessed and aligned."
        />
      ) : (
        <div className="border border-rule rounded overflow-x-auto bg-surface">
          <table className="ledger-table">
            <thead>
              <tr>
                <th className="w-44">Rule Code</th>
                <th className="w-24">Entity</th>
                <th className="w-28">Severity</th>
                <th>Finding</th>
              </tr>
            </thead>
            <tbody>
              {gapsQuery.data.map((g, i) => (
                <tr key={i}>
                  <td className="font-mono text-[12px] text-navy">{g.code}</td>
                  <td className="font-mono text-[12px]">{g.entity}</td>
                  <td>
                    <StatusBadge
                      status={g.severity === "critical" ? "expired" : g.severity === "moderate" ? "pending" : "draft"}
                      label={g.severity}
                    />
                  </td>
                  <td className="text-[13px]">{g.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Attainment Tab ──
export function WorkspaceAttainmentTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [running, setRunning] = useState(false);
  const [traceCoId, setTraceCoId] = useState<string | null>(null);

  const latestQuery = useQuery({
    queryKey: ["teacher-attainment", subjectId],
    queryFn: () =>
      apiRequest<{
        run_id: string | null;
        is_stale: boolean;
        engine_version?: string;
        co_results: Array<{
          co_id: string;
          co: string;
          students_evaluated: number;
          internal_pct: number | null;
          end_sem_pct: number | null;
          direct_level: number | null;
          indirect_level: number | null;
          final_level: number | null;
          target: number;
          is_weak: boolean;
          severity: string | null;
        }>;
        po_results: Array<{ po: string; course_level: number; contributing_cos: string[] }>;
        pso_results: Array<{ pso: string; course_level: number; contributing_cos: string[] }>;
      }>(`/teacher/subjects/${subjectId}/attainment/latest`),
  });

  const traceQuery = useQuery({
    queryKey: ["teacher-trace", subjectId, traceCoId],
    queryFn: () =>
      apiRequest<{
        co_code: string;
        students_evaluated: number;
        students_excluded: number;
        survey_count: number;
        survey_mean: number | null;
        direct_level: number | null;
        indirect_level: number | null;
        final_level: number | null;
        tools_used: Array<{
          assessment_name: string;
          weight: number;
          pct_attained: number;
          level: number;
        }>;
      }>(`/teacher/subjects/${subjectId}/attainment/trace/${traceCoId}`),
    enabled: Boolean(traceCoId),
  });

  const runEngine = async () => {
    setRunning(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/attainment/run`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["teacher-attainment", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-remedial", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-report", subjectId] });
      pushToast("Deterministic attainment run completed.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Attainment run failed.", "error");
    } finally {
      setRunning(false);
    }
  };

  const d = latestQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-[13px] text-ink-soft">
          Computed deterministically via Pandas (no AI involved).
          {d?.is_stale && (
            <span className="ml-2 text-bad font-medium">
              Stale — data changed after last run. Re-run attainment.
            </span>
          )}
        </div>
        <Button loading={running} onClick={() => void runEngine()}>
          {d?.run_id ? "Re-run attainment" : "Run attainment"}
        </Button>
      </div>

      {!d?.run_id ? (
        <EmptyState
          title="Attainment has not been run yet"
          description="Ensure assessment weights sum to 100%, then click Run attainment."
          action={<Button onClick={() => void runEngine()}>Run attainment</Button>}
        />
      ) : (
        <div className="space-y-6">
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>CO</th>
                  <th>Students</th>
                  <th>In-Sem %</th>
                  <th>End-Sem %</th>
                  <th>Direct</th>
                  <th>Indirect</th>
                  <th>Final</th>
                  <th>Status</th>
                  <th>Explain</th>
                </tr>
              </thead>
              <tbody>
                {d.co_results.map((c) => (
                  <tr key={c.co_id}>
                    <td className="font-mono font-medium text-navy">{c.co}</td>
                    <td className="font-mono tabular-nums">{c.students_evaluated}</td>
                    <td className="font-mono tabular-nums">
                      {c.internal_pct !== null ? `${c.internal_pct.toFixed(1)}%` : "—"}
                    </td>
                    <td className="font-mono tabular-nums">
                      {c.end_sem_pct !== null ? `${c.end_sem_pct.toFixed(1)}%` : "—"}
                    </td>
                    <td className="font-mono tabular-nums">
                      {c.direct_level !== null ? c.direct_level.toFixed(2) : "—"}
                    </td>
                    <td className="font-mono tabular-nums">
                      {c.indirect_level !== null ? c.indirect_level.toFixed(2) : "—"}
                    </td>
                    <td>
                      <LevelCell value={c.final_level} />
                    </td>
                    <td>
                      <StatusBadge
                        status={c.is_weak ? "expired" : "active"}
                        label={c.is_weak ? `Weak (${c.severity})` : "Met"}
                      />
                    </td>
                    <td>
                      <button
                        type="button"
                        onClick={() => setTraceCoId(c.co_id)}
                        className="text-[12px] text-navy underline underline-offset-4 hover:text-maroon"
                      >
                        How?
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <CoAttainmentBarChart data={d.co_results} target={d.co_results[0]?.target ?? 2.0} />
            <PoRadarChart
              data={[
                ...d.po_results.map((p) => ({ label: p.po, value: p.course_level })),
                ...d.pso_results.map((p) => ({ label: p.pso, value: p.course_level })),
              ]}
            />
          </div>
        </div>
      )}

      <Drawer
        open={Boolean(traceCoId)}
        title={`Calculation Trace · ${traceQuery.data?.co_code ?? ""}`}
        onClose={() => setTraceCoId(null)}
      >
        {traceQuery.data && (
          <div className="space-y-4 text-[13px]">
            <dl className="grid grid-cols-2 gap-3 border-b border-rule pb-3">
              <div>
                <dt className="label-caps">Evaluated</dt>
                <dd className="font-mono mt-0.5">{traceQuery.data.students_evaluated}</dd>
              </div>
              <div>
                <dt className="label-caps">Excluded (absent/blank)</dt>
                <dd className="font-mono mt-0.5">{traceQuery.data.students_excluded}</dd>
              </div>
              <div>
                <dt className="label-caps">Direct level</dt>
                <dd className="font-mono mt-0.5">
                  {traceQuery.data.direct_level?.toFixed(2) ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="label-caps">Indirect (Survey mean)</dt>
                <dd className="font-mono mt-0.5">
                  {traceQuery.data.indirect_level?.toFixed(2) ?? "N/A"}
                  {traceQuery.data.survey_mean
                    ? ` (mean ${traceQuery.data.survey_mean.toFixed(2)}/5)`
                    : ""}
                </dd>
              </div>
            </dl>
            <div>
              <div className="label-caps mb-2">Assessment Contributions</div>
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th>Tool</th>
                    <th>Weight</th>
                    <th>% Attained</th>
                    <th>Level</th>
                  </tr>
                </thead>
                <tbody>
                  {traceQuery.data.tools_used.map((t, i) => (
                    <tr key={i}>
                      <td>{t.assessment_name}</td>
                      <td className="font-mono">{(t.weight * 100).toFixed(0)}%</td>
                      <td className="font-mono">{t.pct_attained.toFixed(1)}%</td>
                      <td className="font-mono">{t.level}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}

// ── Remedial Tab ──
export function WorkspaceRemedialTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["teacher-remedial", subjectId],
    queryFn: () =>
      apiRequest<{
        weak_cos: Array<{
          flag_id: string;
          co_id: string;
          co_code: string;
          severity: string;
          gap: number;
          probable_causes: string[];
          status: string;
        }>;
        actions: Array<{
          id: string;
          co_code: string;
          title: string;
          description: string;
          type: string;
          status: string;
        }>;
      }>(`/teacher/subjects/${subjectId}/remedial`),
  });

  const [addingFor, setAddingFor] = useState<{ flag_id: string; co_id: string; co_code: string } | null>(null);
  const [form, setForm] = useState({ title: "", description: "", type: "remedial_session" });
  const [suggesting, setSuggesting] = useState(false);

  const suggestAi = async () => {
    setSuggesting(true);
    try {
      const resp = await apiRequest<{ suggestions: Array<{ id: string }>; source: string }>(
        `/teacher/subjects/${subjectId}/ai/analyze`,
        {
          method: "POST",
          body: JSON.stringify({ tasks: ["remedial"] }),
        },
      );
      await qc.invalidateQueries({ queryKey: ["teacher-ai-suggestions", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-review-queue"] });
      if (resp.suggestions.length === 0) {
        pushToast("No remedial suggestions were generated. Try again or add one manually.", "error");
        return;
      }
      pushToast(`${resp.suggestions.length} remedial suggestion(s) staged in AI Review.`);
      navigate(`/teacher/subjects/${subjectId}/review`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not generate suggestions.", "error");
    } finally {
      setSuggesting(false);
    }
  };

  const createAction = async (e: FormEvent) => {
    e.preventDefault();
    if (!addingFor) return;
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/remedial`, {
        method: "POST",
        body: JSON.stringify({
          weak_co_flag_id: addingFor.flag_id,
          course_outcome_id: addingFor.co_id,
          ...form,
        }),
      });
      setAddingFor(null);
      setForm({ title: "", description: "", type: "remedial_session" });
      await qc.invalidateQueries({ queryKey: ["teacher-remedial", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-report", subjectId] });
      pushToast("Remedial action saved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save action.", "error");
    }
  };

  const weak = query.data?.weak_cos ?? [];
  const actions = query.data?.actions ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] text-ink-soft">
          Record targeted remedial interventions for each weak CO before submitting your report.
        </p>
        {weak.length > 0 && (
          <Button variant="secondary" loading={suggesting} onClick={() => void suggestAi()}>
            Suggest interventions (AI)
          </Button>
        )}
      </div>

      {!weak.length ? (
        <EmptyState
          title="No weak COs flagged"
          description="Run attainment first or verify that all COs meet the target level."
        />
      ) : (
        <div className="space-y-3">
          {weak.map((w) => (
            <div key={w.flag_id} className="bg-surface border border-rule rounded p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold text-navy">{w.co_code}</span>
                  <StatusBadge status="expired" label={`${w.severity} · gap ${w.gap.toFixed(2)}`} />
                </div>
                <Button size="sm" onClick={() => setAddingFor(w)}>
                  Add remedial action
                </Button>
              </div>
              <ul className="list-disc pl-5 text-[12px] text-ink-soft space-y-0.5">
                {w.probable_causes.map((c, idx) => (
                  <li key={idx}>{c}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}

      {actions.length > 0 && (
        <div className="border border-rule rounded overflow-x-auto bg-surface">
          <table className="ledger-table">
            <thead>
              <tr>
                <th className="w-20">CO</th>
                <th>Intervention</th>
                <th className="w-36">Type</th>
                <th className="w-28">Status</th>
              </tr>
            </thead>
            <tbody>
              {actions.map((a) => (
                <tr key={a.id}>
                  <td className="font-mono font-medium text-navy">{a.co_code}</td>
                  <td>
                    <div className="font-medium">{a.title}</div>
                    <div className="text-[12px] text-ink-soft">{a.description}</div>
                  </td>
                  <td className="font-mono text-[12px]">{a.type}</td>
                  <td>
                    <StatusBadge status={a.status === "completed" ? "active" : "draft"} label={a.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={Boolean(addingFor)}
        title={`Add Remedial Plan · ${addingFor?.co_code ?? ""}`}
        onClose={() => setAddingFor(null)}
      >
        <form onSubmit={(e) => void createAction(e)} className="space-y-4">
          <Field label="Title">
            <input
              required
              className={INPUT_CLS}
              value={form.title}
              onChange={(e) => setForm((p) => ({ ...p, title: e.target.value }))}
            />
          </Field>
          <Field label="Type">
            <select
              className={INPUT_CLS}
              value={form.type}
              onChange={(e) => setForm((p) => ({ ...p, type: e.target.value }))}
            >
              <option value="remedial_session">Remedial Session</option>
              <option value="targeted_assignment">Targeted Assignment</option>
              <option value="revised_teaching">Revised Teaching</option>
              <option value="re_assessment">Re-Assessment</option>
            </select>
          </Field>
          <Field label="Description">
            <textarea
              required
              rows={3}
              className={TEXTAREA_CLS}
              value={form.description}
              onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
            />
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAddingFor(null)}>
              Cancel
            </Button>
            <Button type="submit">Save action</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

// ── Report & Submission Tab ──
export function WorkspaceReportTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [submitting, setSubmitting] = useState(false);

  const query = useQuery({
    queryKey: ["teacher-report", subjectId],
    queryFn: () =>
      apiRequest<{
        report_status: string;
        report_version: number;
        hod_remarks: string | null;
        can_submit: boolean;
        submission_blockers: Array<{ code: string; message: string; tab: string }>;
        co_results: Array<{ co: string; final_level: number | null; is_weak: boolean }>;
      }>(`/teacher/subjects/${subjectId}/report/preview`),
  });

  const download = async (format: "pdf" | "xlsx") => {
    const token = getStoredToken();
    const resp = await fetch(`/api/v1/teacher/subjects/${subjectId}/report/download?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) {
      pushToast("Download failed.", "error");
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `OBE_Report.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const submit = async () => {
    setSubmitting(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/report/submit`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["teacher-report", subjectId] });
      pushToast("Subject report submitted to Head of Department.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Submission failed.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const d = query.data;
  if (!d) return <div className="text-[13px] text-ink-soft">Loading report preview…</div>;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <StatusBadge
            status={d.report_status === "approved" ? "active" : d.report_status === "returned" ? "expired" : "pending"}
            label={`${d.report_status.toUpperCase()} (v${d.report_version})`}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => void download("pdf")}>
            <Download className="w-4 h-4" /> Download PDF
          </Button>
          <Button variant="secondary" onClick={() => void download("xlsx")}>
            <Download className="w-4 h-4" /> Download Excel
          </Button>
          <Button
            loading={submitting}
            disabled={!d.can_submit}
            onClick={() => void submit()}
          >
            Submit to HoD
          </Button>
        </div>
      </div>

      {d.hod_remarks && (
        <div className="bg-[#faf4e4] border border-gold/50 rounded p-4 text-[13px]">
          <div className="label-caps mb-1">HoD Remarks</div>
          <div>{d.hod_remarks}</div>
        </div>
      )}

      {d.submission_blockers.length > 0 && (
        <div className="bg-[#fdf4f4] border border-bad/40 rounded p-4 space-y-1.5">
          <div className="text-[12px] font-semibold text-bad">
            Complete these items before submitting:
          </div>
          {d.submission_blockers.map((b) => (
            <div key={b.code} className="text-[13px]">
              • {b.message}{" "}
              <Link
                to={`/teacher/subjects/${subjectId}/${b.tab}`}
                className="text-maroon underline underline-offset-4 font-medium"
              >
                Fix →
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

