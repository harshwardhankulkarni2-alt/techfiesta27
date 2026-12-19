import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Plus, Trash2, Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiRequest, ApiError, type BloomLevel } from "../../api/client";
import {
  Button,
  EmptyState,
  Field,
  INPUT_CLS,
  Modal,
  StatusBadge,
  TEXTAREA_CLS,
  useToast,
} from "../../components/ui/primitives";

// ── Overview Tab ──
export function WorkspaceOverviewTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const wsQuery = useQuery({
    queryKey: ["teacher-workspace", subjectId],
    queryFn: () =>
      apiRequest<{
        counts: {
          course_outcomes: number;
          students_enrolled: number;
          assessments: number;
          teaching_materials: number;
        };
      }>(`/teacher/subjects/${subjectId}/workspace`),
  });
  const counts = wsQuery.data?.counts;

  const steps = [
    {
      label: "1. Define Course Outcomes",
      done: (counts?.course_outcomes ?? 0) >= 3,
      to: `/teacher/subjects/${subjectId}/outcomes`,
    },
    {
      label: "2. Map COs to POs / PSOs",
      done: false,
      to: `/teacher/subjects/${subjectId}/mapping`,
    },
    {
      label: "3. Upload Teaching Materials (optional)",
      done: (counts?.teaching_materials ?? 0) > 0,
      to: `/teacher/subjects/${subjectId}/materials`,
    },
    {
      label: "4. Configure Assessments & Questions",
      done: (counts?.assessments ?? 0) > 0,
      to: `/teacher/subjects/${subjectId}/assessments`,
    },
    {
      label: "5. Upload Roster & Survey",
      done: (counts?.students_enrolled ?? 0) > 0,
      to: `/teacher/subjects/${subjectId}/students`,
    },
    {
      label: "6. Review AI Suggestions",
      done: false,
      to: `/teacher/subjects/${subjectId}/review`,
    },
    {
      label: "7. Run Attainment & Explain",
      done: false,
      to: `/teacher/subjects/${subjectId}/attainment`,
    },
    {
      label: "8. Remedial Plan & Submit Report",
      done: false,
      to: `/teacher/subjects/${subjectId}/report`,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-surface border border-rule rounded p-4">
          <div className="label-caps">Course Outcomes</div>
          <div className="font-serif text-[26px] font-semibold text-navy mt-1 tabular-nums">
            {counts?.course_outcomes ?? 0}
          </div>
        </div>
        <div className="bg-surface border border-rule rounded p-4">
          <div className="label-caps">Enrolled Students</div>
          <div className="font-serif text-[26px] font-semibold text-navy mt-1 tabular-nums">
            {counts?.students_enrolled ?? 0}
          </div>
        </div>
        <div className="bg-surface border border-rule rounded p-4">
          <div className="label-caps">Assessments</div>
          <div className="font-serif text-[26px] font-semibold text-navy mt-1 tabular-nums">
            {counts?.assessments ?? 0}
          </div>
        </div>
        <div className="bg-surface border border-rule rounded p-4">
          <div className="label-caps">Teaching Materials</div>
          <div className="font-serif text-[26px] font-semibold text-navy mt-1 tabular-nums">
            {counts?.teaching_materials ?? 0}
          </div>
        </div>
      </div>

      <section className="bg-surface border border-rule rounded divide-y divide-rule">
        <div className="px-4 py-3 font-serif text-[16px] font-semibold text-navy">
          Guided Workflow Checklist
        </div>
        {steps.map((st) => (
          <Link
            key={st.label}
            to={st.to}
            className="flex items-center justify-between px-4 py-3 text-[13px] hover:bg-surface-hover transition-colors"
          >
            <span className="font-medium text-ink">{st.label}</span>
            <span className="text-[12px] text-maroon font-medium">
              {st.done ? "In place · Open →" : "Open →"}
            </span>
          </Link>
        ))}
      </section>
    </div>
  );
}

// ── Outcomes Tab ──
export function WorkspaceOutcomesTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const cosQuery = useQuery({
    queryKey: ["teacher-cos", subjectId],
    queryFn: () =>
      apiRequest<
        Array<{
          id: string;
          code: string;
          statement: string;
          bloom_level: number;
          bloom_verb: string;
          status: string;
          version: number;
        }>
      >(`/teacher/subjects/${subjectId}/cos`),
  });
  const bloomsQuery = useQuery({
    queryKey: ["shared-blooms"],
    queryFn: () => apiRequest<BloomLevel[]>("/shared/blooms"),
  });

  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ code: "", statement: "", bloom_level: 3 });
  const [analyzing, setAnalyzing] = useState(false);

  const addCo = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/cos`, {
        method: "POST",
        body: JSON.stringify(form),
      });
      setOpen(false);
      setForm({ code: "", statement: "", bloom_level: 3 });
      await qc.invalidateQueries({ queryKey: ["teacher-cos", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      pushToast("Course Outcome added.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not add CO.", "error");
    }
  };

  const removeCo = async (coId: string) => {
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/cos/${coId}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["teacher-cos", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      pushToast("Course Outcome deleted.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not delete CO.", "error");
    }
  };

  const uploadCos = async (file: File) => {
    const fd = new FormData();
    fd.append("kind", "syllabus");
    fd.append("file", file);
    try {
      const resp = await apiRequest<{ parsed_summary?: { imported_cos?: number } }>(
        `/teacher/subjects/${subjectId}/uploads`,
        { method: "POST", body: fd },
      );
      await qc.invalidateQueries({ queryKey: ["teacher-cos", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      pushToast(`Imported ${resp.parsed_summary?.imported_cos ?? 0} CO(s).`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Upload failed.", "error");
    }
  };

  const analyzeCoQuality = async () => {
    setAnalyzing(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/ai/analyze`, {
        method: "POST",
        body: JSON.stringify({ tasks: ["co_quality"] }),
      });
      await qc.invalidateQueries({ queryKey: ["teacher-ai-suggestions", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-ai-status", subjectId] });
      pushToast("CO quality analysis staged for your review.");
      navigate(`/teacher/subjects/${subjectId}/review`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Analysis failed.", "error");
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            onClick={() => {
              setForm({
                code: `CO${(cosQuery.data?.length ?? 0) + 1}`,
                statement: "",
                bloom_level: 3,
              });
              setOpen(true);
            }}
          >
            <Plus className="w-4 h-4" /> Add CO
          </Button>
          <Button variant="secondary" loading={analyzing} onClick={() => void analyzeCoQuality()}>
            Analyze CO quality (AI)
          </Button>
        </div>
        <div className="flex items-center gap-3">
          <a
            href="/api/v1/templates/cos.xlsx"
            className="inline-flex items-center gap-1.5 text-[12px] text-navy underline underline-offset-4"
          >
            <Download className="w-3.5 h-3.5" /> CO template (.xlsx)
          </a>
          <label className="inline-flex items-center gap-1.5 h-8 px-3 text-[12px] font-medium border border-rule-strong rounded bg-surface hover:bg-surface-hover cursor-pointer">
            <Upload className="w-3.5 h-3.5" /> Upload COs
            <input
              type="file"
              accept=".xlsx,.csv,.pdf"
              className="sr-only"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void uploadCos(f);
                e.currentTarget.value = "";
              }}
            />
          </label>
        </div>
      </div>

      {!cosQuery.data?.length ? (
        <EmptyState
          title="No Course Outcomes defined"
          description="Add COs manually or upload a CSV/Excel file using the template."
          action={<Button onClick={() => setOpen(true)}>Add first CO</Button>}
        />
      ) : (
        <div className="border border-rule rounded overflow-x-auto bg-surface">
          <table className="ledger-table">
            <thead>
              <tr>
                <th className="w-20">Code</th>
                <th>Statement</th>
                <th className="w-24">Bloom</th>
                <th className="w-24">Version</th>
                <th className="w-28">Status</th>
                <th className="w-16"></th>
              </tr>
            </thead>
            <tbody>
              {cosQuery.data.map((co) => (
                <tr key={co.id}>
                  <td className="font-mono font-medium text-navy">{co.code}</td>
                  <td>{co.statement}</td>
                  <td className="font-mono text-[12px]">
                    L{co.bloom_level} · {co.bloom_verb}
                  </td>
                  <td className="font-mono text-[12px]">v{co.version}</td>
                  <td>
                    <StatusBadge status={co.status} />
                  </td>
                  <td>
                    <button
                      type="button"
                      aria-label={`Delete ${co.code}`}
                      onClick={() => void removeCo(co.id)}
                      className="p-1 text-ink-faint hover:text-bad"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={open} title="Add Course Outcome" onClose={() => setOpen(false)}>
        <form onSubmit={(e) => void addCo(e)} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Code">
              <input
                required
                className={INPUT_CLS}
                value={form.code}
                onChange={(e) => setForm((p) => ({ ...p, code: e.target.value.toUpperCase() }))}
              />
            </Field>
            <Field label="Bloom level">
              <select
                className={INPUT_CLS}
                value={form.bloom_level}
                onChange={(e) => setForm((p) => ({ ...p, bloom_level: Number(e.target.value) }))}
              >
                {(bloomsQuery.data ?? []).map((b) => (
                  <option key={b.level} value={b.level}>
                    L{b.level} {b.name}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <Field label="Statement">
            <textarea
              required
              rows={3}
              className={TEXTAREA_CLS}
              value={form.statement}
              onChange={(e) => setForm((p) => ({ ...p, statement: e.target.value }))}
            />
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Add CO</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

// ── Mapping Workbench Tab (click cell 0 -> 1 -> 2 -> 3) ──
export function WorkspaceMappingTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["teacher-mapping", subjectId],
    queryFn: () =>
      apiRequest<{
        cos: Array<{ id: string; code: string; statement: string; bloom_level: number }>;
        pos: Array<{ id: string; code: string; title: string }>;
        psos: Array<{ id: string; code: string; title: string }>;
        co_po_matrix: Record<string, Record<string, number>>;
        co_pso_matrix: Record<string, Record<string, number>>;
      }>(`/teacher/subjects/${subjectId}/mapping`),
  });

  const [poDraft, setPoDraft] = useState<Record<string, Record<string, number>> | null>(null);
  const [psoDraft, setPsoDraft] = useState<Record<string, Record<string, number>> | null>(null);
  const [saving, setSaving] = useState(false);
  const [suggesting, setSuggesting] = useState(false);

  const poMatrix = poDraft ?? query.data?.co_po_matrix ?? {};
  const psoMatrix = psoDraft ?? query.data?.co_pso_matrix ?? {};

  const cycle = (
    matrix: Record<string, Record<string, number>>,
    coId: string,
    targetId: string,
  ): Record<string, Record<string, number>> => {
    const current = matrix[coId]?.[targetId] ?? 0;
    const next = (current + 1) % 4;
    return {
      ...matrix,
      [coId]: { ...(matrix[coId] ?? {}), [targetId]: next },
    };
  };

  const saveMatrices = async () => {
    setSaving(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/co-po-matrix`, {
        method: "PUT",
        body: JSON.stringify(poMatrix),
      });
      await apiRequest(`/teacher/subjects/${subjectId}/co-pso-matrix`, {
        method: "PUT",
        body: JSON.stringify(psoMatrix),
      });
      setPoDraft(null);
      setPsoDraft(null);
      await qc.invalidateQueries({ queryKey: ["teacher-mapping", subjectId] });
      pushToast("CO–PO–PSO mapping saved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save mapping.", "error");
    } finally {
      setSaving(false);
    }
  };

  const suggestMapping = async () => {
    setSuggesting(true);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/ai/analyze`, {
        method: "POST",
        body: JSON.stringify({ tasks: ["co_po_map"] }),
      });
      await qc.invalidateQueries({ queryKey: ["teacher-ai-suggestions", subjectId] });
      pushToast("AI mapping suggestions staged for review.");
      navigate(`/teacher/subjects/${subjectId}/review`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not generate suggestions.", "error");
    } finally {
      setSuggesting(false);
    }
  };

  const cellCls = (val: number) =>
    val === 3
      ? "bg-navy text-white font-semibold"
      : val === 2
        ? "bg-[#5a6c8c] text-white font-medium"
        : val === 1
          ? "bg-[#dde2eb] text-navy"
          : "bg-surface text-ink-faint hover:bg-surface-hover";

  const d = query.data;
  if (!d) return <div className="text-[13px] text-ink-soft">Loading mapping matrix…</div>;
  if (!d.cos.length) {
    return (
      <EmptyState
        title="Add Course Outcomes first"
        description="Define COs before mapping them to Program Outcomes."
        action={
          <Link to={`/teacher/subjects/${subjectId}/outcomes`}>
            <Button>Go to Outcomes</Button>
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-[12px] text-ink-soft">
          Click any cell to cycle mapping strength:{" "}
          <span className="font-mono">0 (none) → 1 (slight) → 2 (moderate) → 3 (substantial)</span>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" loading={suggesting} onClick={() => void suggestMapping()}>
            Suggest mapping (AI)
          </Button>
          <Button
            variant="secondary"
            onClick={() => {
              setPoDraft(null);
              setPsoDraft(null);
            }}
          >
            Reset
          </Button>
          <Button loading={saving} onClick={() => void saveMatrices()}>
            Save mapping
          </Button>
        </div>
      </div>

      <div className="border border-rule rounded overflow-x-auto bg-surface">
        <table className="ledger-table">
          <thead>
            <tr>
              <th className="w-20 sticky left-0 bg-surface">CO</th>
              {d.pos.map((p) => (
                <th key={p.id} title={p.title} className="text-center px-2">
                  {p.code}
                </th>
              ))}
              {d.psos.map((p) => (
                <th key={p.id} title={p.title} className="text-center px-2 border-l border-rule">
                  {p.code}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.cos.map((co) => (
              <tr key={co.id}>
                <td
                  title={co.statement}
                  className="font-mono font-medium text-navy sticky left-0 bg-surface"
                >
                  {co.code}
                </td>
                {d.pos.map((p) => {
                  const val = poMatrix[co.id]?.[p.id] ?? 0;
                  return (
                    <td key={p.id} className="p-1.5 text-center">
                      <button
                        type="button"
                        onClick={() => setPoDraft(cycle(poMatrix, co.id, p.id))}
                        className={`w-9 h-8 font-mono text-[12px] border border-rule rounded-sm transition-colors ${cellCls(val)}`}
                      >
                        {val || "—"}
                      </button>
                    </td>
                  );
                })}
                {d.psos.map((p) => {
                  const val = psoMatrix[co.id]?.[p.id] ?? 0;
                  return (
                    <td key={p.id} className="p-1.5 text-center border-l border-rule">
                      <button
                        type="button"
                        onClick={() => setPsoDraft(cycle(psoMatrix, co.id, p.id))}
                        className={`w-9 h-8 font-mono text-[12px] border border-rule rounded-sm transition-colors ${cellCls(val)}`}
                      >
                        {val || "—"}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── Materials Tab ──
export function WorkspaceMaterialsTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["teacher-materials", subjectId],
    queryFn: () =>
      apiRequest<
        Array<{ id: string; title: string; unit_no: number | null; slide_count: number | null; chars: number }>
      >(`/teacher/subjects/${subjectId}/materials`),
  });

  const upload = async (file: File) => {
    const fd = new FormData();
    fd.append("kind", "teaching_material");
    fd.append("file", file);
    try {
      await apiRequest(`/teacher/subjects/${subjectId}/uploads`, { method: "POST", body: fd });
      await qc.invalidateQueries({ queryKey: ["teacher-materials", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      pushToast("Teaching material uploaded.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Upload failed.", "error");
    }
  };

  const remove = async (id: string) => {
    try {
      await apiRequest(`/teacher/materials/${id}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["teacher-materials", subjectId] });
      pushToast("Material deleted.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Delete failed.", "error");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] text-ink-soft">
          Upload PPTX slides or PDF handouts for teaching coverage analysis.
        </p>
        <label className="inline-flex items-center gap-2 h-9 px-3.5 text-[13px] font-medium bg-navy text-white rounded hover:bg-navy-soft cursor-pointer">
          <Upload className="w-4 h-4" /> Upload PPTX / PDF
          <input
            type="file"
            accept=".pptx,.pdf"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void upload(f);
              e.currentTarget.value = "";
            }}
          />
        </label>
      </div>

      {!query.data?.length ? (
        <EmptyState
          title="No teaching materials uploaded"
          description="Optional, though helpful for CO coverage and teaching suggestions."
        />
      ) : (
        <div className="border border-rule rounded overflow-x-auto bg-surface">
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Title</th>
                <th className="w-28">Slides / Pages</th>
                <th className="w-32">Extracted Text</th>
                <th className="w-20">Action</th>
              </tr>
            </thead>
            <tbody>
              {query.data.map((m) => (
                <tr key={m.id}>
                  <td className="font-medium text-navy">{m.title}</td>
                  <td className="font-mono tabular-nums">{m.slide_count ?? "—"}</td>
                  <td className="font-mono text-[12px] text-ink-soft">
                    {m.chars.toLocaleString()} chars
                  </td>
                  <td>
                    <button
                      type="button"
                      aria-label={`Delete ${m.title}`}
                      onClick={() => void remove(m.id)}
                      className="p-1 text-ink-faint hover:text-bad"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Students, Survey & Attendance Tab ──
export function WorkspaceStudentsTab() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["teacher-students", subjectId],
    queryFn: () =>
      apiRequest<Array<{ id: string; roll_no: string; pseudonym_name: string; division: string }>>(
        `/teacher/subjects/${subjectId}/students`,
      ),
  });

  const uploadKind = async (kind: "roster" | "survey" | "attendance", file: File) => {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    try {
      const resp = await apiRequest<{ status: string; error_count: number }>(
        `/teacher/subjects/${subjectId}/uploads`,
        { method: "POST", body: fd },
      );
      await qc.invalidateQueries({ queryKey: ["teacher-students", subjectId] });
      await qc.invalidateQueries({ queryKey: ["teacher-workspace", subjectId] });
      if (resp.error_count > 0) {
        pushToast(`${kind} uploaded with ${resp.error_count} error(s). Check Validation Log.`, "error");
      } else {
        pushToast(`${kind} uploaded successfully.`);
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Upload failed.", "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {(
          [
            { kind: "roster", title: "Student Roster", tpl: "/api/v1/templates/roster.xlsx" },
            { kind: "survey", title: "Course-Exit Survey", tpl: "/api/v1/templates/survey.xlsx" },
            { kind: "attendance", title: "Attendance", tpl: "/api/v1/templates/attendance.xlsx" },
          ] as const
        ).map((card) => (
          <div key={card.kind} className="bg-surface border border-rule rounded p-4 space-y-3">
            <div className="font-serif text-[16px] font-semibold text-navy">{card.title}</div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <a
                href={card.tpl}
                className="text-[12px] text-navy underline underline-offset-4 inline-flex items-center gap-1"
              >
                <Download className="w-3.5 h-3.5" /> Template
              </a>
              <label className="inline-flex items-center gap-1.5 h-8 px-3 text-[12px] font-medium bg-navy text-white rounded cursor-pointer hover:bg-navy-soft">
                <Upload className="w-3.5 h-3.5" /> Upload
                <input
                  type="file"
                  accept=".xlsx,.csv"
                  className="sr-only"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void uploadKind(card.kind, f);
                    e.currentTarget.value = "";
                  }}
                />
              </label>
            </div>
          </div>
        ))}
      </div>

      {!query.data?.length ? (
        <EmptyState
          title="No students enrolled yet"
          description="Upload the student roster using the template above."
        />
      ) : (
        <div className="border border-rule rounded overflow-x-auto bg-surface">
          <table className="ledger-table">
            <thead>
              <tr>
                <th className="w-32">Roll No.</th>
                <th>Student (Pseudonym)</th>
                <th className="w-24">Division</th>
              </tr>
            </thead>
            <tbody>
              {query.data.slice(0, 100).map((s) => (
                <tr key={s.id}>
                  <td className="font-mono font-medium text-navy">{s.roll_no}</td>
                  <td>{s.pseudonym_name}</td>
                  <td className="font-mono text-[12px]">{s.division}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

