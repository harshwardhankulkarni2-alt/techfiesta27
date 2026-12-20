import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import {
  apiRequest,
  ApiError,
  type ActionItem,
  type AttainmentSettings,
  type Programme,
  type ProgramOutcome,
  type ProgramSpecificOutcome,
} from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import {
  Button,
  EmptyState,
  Field,
  INPUT_CLS,
  Modal,
  PageHeader,
  StatusBadge,
  TEXTAREA_CLS,
  useToast,
} from "../../components/ui/primitives";

interface HodDashboardData {
  department: { id: string; name: string; code: string };
  current_academic_year: string | null;
  kpis: {
    programmes: number;
    teachers: number;
    subjects: number;
    assigned_subjects: number;
    pending_invites: number;
  };
  subjects: Array<{
    id: string;
    code: string;
    name: string;
    semester: number;
    programme_name: string;
    assigned_teacher_name: string | null;
    is_assigned: boolean;
  }>;
  action_items: ActionItem[];
}

// ── /hod ──
export function HodDashboardPage() {
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ["hod-dashboard"],
    queryFn: () => apiRequest<HodDashboardData>("/hod/dashboard"),
    staleTime: 0,
    refetchInterval: 5_000,
  });

  const d = query.data;

  return (
    <AppShell breadcrumbs={[{ label: "Overview" }]}>
      <PageHeader
        title={d ? `${d.department.name} (${d.department.code})` : "Department Overview"}
        description={
          d?.current_academic_year
            ? `Academic Year ${d.current_academic_year} · Faculty, subjects, and assignments.`
            : "Department setup, faculty invitations, and subject assignments."
        }
        actions={
          <Link to="/hod/subjects/new">
            <Button>Create subject</Button>
          </Link>
        }
      />

      {query.isLoading ? (
        <div className="mt-6 text-[13px] text-ink-soft">Loading dashboard…</div>
      ) : query.isError || !d ? (
        <div className="mt-6 text-[13px] text-bad">Could not load department dashboard.</div>
      ) : (
        <div className="mt-6 space-y-7">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Link
              to="/hod/teachers"
              className="bg-surface border border-rule hover:border-[#1F5F5B] rounded p-4 transition-colors"
            >
              <div className="label-caps">Teachers</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.teachers}
              </div>
              {d.kpis.pending_invites > 0 && (
                <div className="text-[11px] text-warn mt-0.5">
                  {d.kpis.pending_invites} invite(s) pending
                </div>
              )}
            </Link>
            <Link
              to="/hod/subjects"
              className="bg-surface border border-rule hover:border-[#1F5F5B] rounded p-4 transition-colors"
            >
              <div className="label-caps">Subjects</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.subjects}
              </div>
            </Link>
            <Link
              to="/hod/assignments"
              className="bg-surface border border-rule hover:border-[#1F5F5B] rounded p-4 transition-colors"
            >
              <div className="label-caps">Assigned</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.assigned_subjects} / {d.kpis.subjects}
              </div>
            </Link>
            <Link
              to="/hod/setup"
              className="bg-surface border border-rule hover:border-[#1F5F5B] rounded p-4 transition-colors"
            >
              <div className="label-caps">Programmes</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.programmes}
              </div>
            </Link>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <section className="lg:col-span-2">
              <h2 className="text-[20px] font-semibold text-navy mb-3">Subjects</h2>
              {!d.subjects.length ? (
                <EmptyState
                  title="No subjects created yet"
                  description="Set up a programme first, then create subjects and assign faculty."
                  action={
                    <Link to={d.kpis.programmes ? "/hod/subjects/new" : "/hod/setup"}>
                      <Button>
                        {d.kpis.programmes ? "Create subject" : "Open department setup"}
                      </Button>
                    </Link>
                  }
                />
              ) : (
                <div className="border border-rule rounded overflow-x-auto bg-surface">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th className="w-24">Code</th>
                        <th>Subject</th>
                        <th className="w-20">Sem</th>
                        <th>Faculty</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.subjects.map((s) => (
                        <tr
                          key={s.id}
                          onClick={() => navigate(`/hod/subjects/${s.id}`)}
                          className="cursor-pointer"
                        >
                          <td className="font-mono font-medium text-navy">{s.code}</td>
                          <td className="font-medium">{s.name}</td>
                          <td className="font-mono tabular-nums">{s.semester}</td>
                          <td>
                            {s.assigned_teacher_name ? (
                              <span>{s.assigned_teacher_name}</span>
                            ) : (
                              <StatusBadge status="not_invited" label="Unassigned" />
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section>
              <h2 className="text-[20px] font-semibold text-navy mb-3">Action Items</h2>
              <div className="bg-surface border border-rule rounded divide-y divide-rule">
                {!d.action_items.length ? (
                  <div className="p-4 text-[13px] text-ink-soft">
                    Department onboarding is up to date.
                  </div>
                ) : (
                  d.action_items.map((item, i) => (
                    <Link
                      key={i}
                      to={item.to}
                      className="block p-3.5 text-[13px] hover:bg-surface-hover transition-colors"
                    >
                      <span
                        className={
                          item.severity === "bad"
                            ? "text-bad font-medium"
                            : item.severity === "warn"
                              ? "text-warn font-medium"
                              : "text-info font-medium"
                        }
                      >
                        •
                      </span>{" "}
                      <span>{item.label}</span>
                    </Link>
                  ))
                )}
              </div>
            </section>
          </div>
        </div>
      )}
    </AppShell>
  );
}

// ── /hod/setup ──
type SetupTab = "programmes" | "pos" | "psos" | "settings";

export function HodSetupPage() {
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [tab, setTab] = useState<SetupTab>("programmes");
  const [selectedProgId, setSelectedProgId] = useState<string>("");

  const progsQuery = useQuery({
    queryKey: ["hod-programmes"],
    queryFn: () => apiRequest<Programme[]>("/hod/programmes"),
  });

  const activeProgId = selectedProgId || progsQuery.data?.[0]?.id || "";

  const posQuery = useQuery({
    queryKey: ["hod-pos", activeProgId],
    queryFn: () => apiRequest<ProgramOutcome[]>(`/hod/programmes/${activeProgId}/pos`),
    enabled: Boolean(activeProgId),
  });
  const psosQuery = useQuery({
    queryKey: ["hod-psos", activeProgId],
    queryFn: () => apiRequest<ProgramSpecificOutcome[]>(`/hod/programmes/${activeProgId}/psos`),
    enabled: Boolean(activeProgId),
  });
  const settingsQuery = useQuery({
    queryKey: ["hod-settings"],
    queryFn: () => apiRequest<AttainmentSettings>("/hod/attainment-settings"),
  });

  // Programme modal
  const [progOpen, setProgOpen] = useState(false);
  const [progForm, setProgForm] = useState({
    name: "",
    level: "UG" as "UG" | "PG",
    duration_years: "4",
    intake: "120",
  });
  const [savingProg, setSavingProg] = useState(false);

  // PO modal
  const [poOpen, setPoOpen] = useState(false);
  const [editingPo, setEditingPo] = useState<ProgramOutcome | null>(null);
  const [poForm, setPoForm] = useState({ code: "", title: "", description: "" });

  // PSO modal
  const [psoOpen, setPsoOpen] = useState(false);
  const [editingPso, setEditingPso] = useState<ProgramSpecificOutcome | null>(null);
  const [psoForm, setPsoForm] = useState({ code: "", title: "", description: "" });

  // Attainment settings draft
  const [settingsDraft, setSettingsDraft] = useState<AttainmentSettings | null>(null);
  const [savingSettings, setSavingSettings] = useState(false);

  const settingsForm = settingsDraft ?? settingsQuery.data;

  const createProgramme = async (e: FormEvent) => {
    e.preventDefault();
    setSavingProg(true);
    try {
      const created = await apiRequest<Programme>("/hod/programmes", {
        method: "POST",
        body: JSON.stringify({
          name: progForm.name,
          level: progForm.level,
          duration_years: Number(progForm.duration_years),
          intake: progForm.intake ? Number(progForm.intake) : null,
        }),
      });
      setProgOpen(false);
      setProgForm({ name: "", level: "UG", duration_years: "4", intake: "120" });
      setSelectedProgId(created.id);
      await qc.invalidateQueries({ queryKey: ["hod-programmes"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast("Programme created with 12 standard NBA POs.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not create programme.", "error");
    } finally {
      setSavingProg(false);
    }
  };

  const savePo = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeProgId) return;
    try {
      if (editingPo) {
        await apiRequest(`/hod/programmes/${activeProgId}/pos/${editingPo.id}`, {
          method: "PATCH",
          body: JSON.stringify(poForm),
        });
        pushToast("Program Outcome updated.");
      } else {
        await apiRequest(`/hod/programmes/${activeProgId}/pos`, {
          method: "POST",
          body: JSON.stringify(poForm),
        });
        pushToast("Program Outcome added.");
      }
      setPoOpen(false);
      setEditingPo(null);
      await qc.invalidateQueries({ queryKey: ["hod-pos", activeProgId] });
      await qc.invalidateQueries({ queryKey: ["hod-programmes"] });
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save PO.", "error");
    }
  };

  const deletePo = async (poId: string) => {
    try {
      await apiRequest(`/hod/programmes/${activeProgId}/pos/${poId}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["hod-pos", activeProgId] });
      await qc.invalidateQueries({ queryKey: ["hod-programmes"] });
      pushToast("Program Outcome removed.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not remove PO.", "error");
    }
  };

  const savePso = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeProgId) return;
    try {
      if (editingPso) {
        await apiRequest(`/hod/programmes/${activeProgId}/psos/${editingPso.id}`, {
          method: "PATCH",
          body: JSON.stringify(psoForm),
        });
        pushToast("PSO updated.");
      } else {
        await apiRequest(`/hod/programmes/${activeProgId}/psos`, {
          method: "POST",
          body: JSON.stringify(psoForm),
        });
        pushToast("PSO added.");
      }
      setPsoOpen(false);
      setEditingPso(null);
      await qc.invalidateQueries({ queryKey: ["hod-psos", activeProgId] });
      await qc.invalidateQueries({ queryKey: ["hod-programmes"] });
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save PSO.", "error");
    }
  };

  const deletePso = async (psoId: string) => {
    try {
      await apiRequest(`/hod/programmes/${activeProgId}/psos/${psoId}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["hod-psos", activeProgId] });
      await qc.invalidateQueries({ queryKey: ["hod-programmes"] });
      pushToast("PSO removed.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not remove PSO.", "error");
    }
  };

  const saveSettings = async (e: FormEvent) => {
    e.preventDefault();
    if (!settingsForm) return;
    setSavingSettings(true);
    try {
      await apiRequest("/hod/attainment-settings", {
        method: "PUT",
        body: JSON.stringify({
          target_marks_pct: Number(settingsForm.target_marks_pct),
          level3_min_pct: Number(settingsForm.level3_min_pct),
          level2_min_pct: Number(settingsForm.level2_min_pct),
          level1_min_pct: Number(settingsForm.level1_min_pct),
          direct_weight: Number(settingsForm.direct_weight),
          indirect_weight: Number(settingsForm.indirect_weight),
          co_target_level: Number(settingsForm.co_target_level),
          po_target_level: Number(settingsForm.po_target_level),
          default_internal_weight: Number(settingsForm.default_internal_weight),
          default_end_sem_weight: Number(settingsForm.default_end_sem_weight),
          rollup_weighting: settingsForm.rollup_weighting,
        }),
      });
      setSettingsDraft(null);
      await qc.invalidateQueries({ queryKey: ["hod-settings"] });
      pushToast("Attainment settings saved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save settings.", "error");
    } finally {
      setSavingSettings(false);
    }
  };

  const progs = progsQuery.data ?? [];
  const hasProgs = progs.length > 0;
  const hasPsos = (psosQuery.data?.length ?? 0) > 0;

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Department Setup" }]}>
      <PageHeader
        title="Department Setup"
        description="Configure programmes, Program Outcomes (PO1–PO12), PSOs, and NBA attainment thresholds."
      />

      {!hasProgs ? (
        <div className="mt-5 px-4 py-3 bg-[#faf4e4] border border-gold/50 rounded text-[13px] text-[#5e460d]">
          Step 1 of 3: Add a programme to automatically seed the 12 standard NBA Program Outcomes.
        </div>
      ) : !hasPsos ? (
        <div className="mt-5 px-4 py-3 bg-[#eef3f8] border border-info/40 rounded text-[13px] text-info flex flex-wrap items-center justify-between gap-2">
          <span>Step 2 of 3: Add Program Specific Outcomes (PSOs) for your programme.</span>
          <Button size="sm" variant="secondary" onClick={() => setTab("psos")}>
            Open PSOs tab
          </Button>
        </div>
      ) : (
        <div className="mt-5 px-4 py-3 bg-[#eaf2ed] border border-ok/35 rounded text-[13px] text-ok flex flex-wrap items-center justify-between gap-2">
          <span>Programme structure is ready. Next step: invite teachers to your department.</span>
          <Link to="/hod/teachers">
            <Button size="sm" variant="secondary">
              Go to Teachers →
            </Button>
          </Link>
        </div>
      )}

      {/* Tabs */}
      <div className="mt-6 flex flex-wrap gap-1 border-b border-rule">
        {(
          [
            ["programmes", "Programmes"],
            ["pos", "Program Outcomes"],
            ["psos", "PSOs"],
            ["settings", "Attainment Settings"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={[
              "px-4 py-2.5 text-[13px] font-medium border-b-2 -mb-[1px] transition-colors",
              tab === key
                ? "border-navy text-navy"
                : "border-transparent text-ink-soft hover:text-navy",
            ].join(" ")}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Programme selector when on POs / PSOs */}
      {(tab === "pos" || tab === "psos") && hasProgs && (
        <div className="mt-4 flex items-center gap-3">
          <span className="label-caps">Programme</span>
          <select
            className={`${INPUT_CLS} max-w-sm`}
            value={activeProgId}
            onChange={(e) => setSelectedProgId(e.target.value)}
          >
            {progs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.level})
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="mt-5">
        {tab === "programmes" && (
          <div className="space-y-4">
            <div className="flex justify-end">
              <Button onClick={() => setProgOpen(true)}>
                <Plus className="w-4 h-4" /> Add programme
              </Button>
            </div>
            {!progs.length ? (
              <EmptyState
                title="No programmes yet"
                description="Add a degree programme (e.g., B.E. Information Technology). Standard NBA PO1–PO12 will be pre-seeded."
                action={<Button onClick={() => setProgOpen(true)}>Add programme</Button>}
              />
            ) : (
              <div className="border border-rule rounded overflow-x-auto bg-surface">
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th>Programme</th>
                      <th className="w-24">Level</th>
                      <th className="w-28">Duration</th>
                      <th className="w-24">Intake</th>
                      <th className="w-20">POs</th>
                      <th className="w-20">PSOs</th>
                    </tr>
                  </thead>
                  <tbody>
                    {progs.map((p) => (
                      <tr key={p.id}>
                        <td className="font-medium text-navy">{p.name}</td>
                        <td>{p.level}</td>
                        <td className="font-mono tabular-nums">{p.duration_years} years</td>
                        <td className="font-mono tabular-nums">{p.intake ?? "—"}</td>
                        <td className="font-mono tabular-nums">{p.po_count}</td>
                        <td className="font-mono tabular-nums">{p.pso_count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {tab === "pos" && (
          <div className="space-y-4">
            {!hasProgs ? (
              <EmptyState
                title="Add a programme first"
                description="Program Outcomes belong to a programme."
                action={<Button onClick={() => setTab("programmes")}>Go to Programmes</Button>}
              />
            ) : (
              <>
                <div className="flex justify-end">
                  <Button
                    onClick={() => {
                      setEditingPo(null);
                      setPoForm({ code: "", title: "", description: "" });
                      setPoOpen(true);
                    }}
                  >
                    <Plus className="w-4 h-4" /> Add PO
                  </Button>
                </div>
                <div className="border border-rule rounded overflow-x-auto bg-surface">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th className="w-20">Code</th>
                        <th className="w-56">Title</th>
                        <th>Description</th>
                        <th className="w-32">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(posQuery.data ?? []).map((po) => (
                        <tr key={po.id}>
                          <td className="font-mono font-medium text-navy">{po.code}</td>
                          <td className="font-medium">{po.title}</td>
                          <td className="text-[12px] text-ink-soft">{po.description}</td>
                          <td>
                            <div className="flex items-center gap-2">
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => {
                                  setEditingPo(po);
                                  setPoForm({
                                    code: po.code,
                                    title: po.title,
                                    description: po.description,
                                  });
                                  setPoOpen(true);
                                }}
                              >
                                Edit
                              </Button>
                              <button
                                type="button"
                                aria-label={`Delete ${po.code}`}
                                onClick={() => void deletePo(po.id)}
                                className="p-1.5 text-ink-faint hover:text-bad"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>
        )}

        {tab === "psos" && (
          <div className="space-y-4">
            {!hasProgs ? (
              <EmptyState
                title="Add a programme first"
                description="Program Specific Outcomes belong to a programme."
                action={<Button onClick={() => setTab("programmes")}>Go to Programmes</Button>}
              />
            ) : (
              <>
                <div className="flex justify-end">
                  <Button
                    onClick={() => {
                      setEditingPso(null);
                      setPsoForm({ code: `PSO${(psosQuery.data?.length ?? 0) + 1}`, title: "", description: "" });
                      setPsoOpen(true);
                    }}
                  >
                    <Plus className="w-4 h-4" /> Add PSO
                  </Button>
                </div>
                {!(psosQuery.data?.length ?? 0) ? (
                  <EmptyState
                    title="No PSOs defined"
                    description="Define 2–3 Program Specific Outcomes for your department."
                  />
                ) : (
                  <div className="border border-rule rounded overflow-x-auto bg-surface">
                    <table className="ledger-table">
                      <thead>
                        <tr>
                          <th className="w-24">Code</th>
                          <th className="w-56">Title</th>
                          <th>Description</th>
                          <th className="w-32">Actions</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(psosQuery.data ?? []).map((pso) => (
                          <tr key={pso.id}>
                            <td className="font-mono font-medium text-navy">{pso.code}</td>
                            <td className="font-medium">{pso.title}</td>
                            <td className="text-[12px] text-ink-soft">{pso.description}</td>
                            <td>
                              <div className="flex items-center gap-2">
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => {
                                    setEditingPso(pso);
                                    setPsoForm({
                                      code: pso.code,
                                      title: pso.title,
                                      description: pso.description,
                                    });
                                    setPsoOpen(true);
                                  }}
                                >
                                  Edit
                                </Button>
                                <button
                                  type="button"
                                  aria-label={`Delete ${pso.code}`}
                                  onClick={() => void deletePso(pso.id)}
                                  className="p-1.5 text-ink-faint hover:text-bad"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {tab === "settings" && settingsForm && (
          <form
            onSubmit={(e) => void saveSettings(e)}
            className="bg-surface border border-rule rounded p-6 max-w-3xl space-y-6"
          >
            <div className="bg-paper border border-rule rounded p-4 text-[13px] text-ink-soft">
              <div className="label-caps mb-1">Active NBA Formula</div>
              Final CO Attainment ={" "}
              <span className="font-mono text-navy">{settingsForm.direct_weight}</span> × Direct +{" "}
              <span className="font-mono text-navy">{settingsForm.indirect_weight}</span> × Indirect
              (Course-Exit Survey scaled 1–5 → 0–3). Student attains CO at ≥{" "}
              <span className="font-mono text-navy">{settingsForm.target_marks_pct}%</span> marks.
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <Field label="Target marks %">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.target_marks_pct}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, target_marks_pct: e.target.value })
                  }
                />
              </Field>
              <Field label="Level 3 min %">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.level3_min_pct}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, level3_min_pct: e.target.value })
                  }
                />
              </Field>
              <Field label="Level 2 min %">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.level2_min_pct}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, level2_min_pct: e.target.value })
                  }
                />
              </Field>
              <Field label="Level 1 min %">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.level1_min_pct}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, level1_min_pct: e.target.value })
                  }
                />
              </Field>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <Field label="Direct weight">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.direct_weight}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, direct_weight: e.target.value })
                  }
                />
              </Field>
              <Field label="Indirect weight">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.indirect_weight}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, indirect_weight: e.target.value })
                  }
                />
              </Field>
              <Field label="CO target level">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.co_target_level}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, co_target_level: e.target.value })
                  }
                />
              </Field>
              <Field label="PO target level">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.po_target_level}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, po_target_level: e.target.value })
                  }
                />
              </Field>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <Field label="Default In-Sem weight">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.default_internal_weight}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, default_internal_weight: e.target.value })
                  }
                />
              </Field>
              <Field label="Default End-Sem weight">
                <input
                  type="number"
                  step="0.01"
                  className={INPUT_CLS}
                  value={settingsForm.default_end_sem_weight}
                  onChange={(e) =>
                    setSettingsDraft({ ...settingsForm, default_end_sem_weight: e.target.value })
                  }
                />
              </Field>
              <Field label="Programme roll-up">
                <select
                  className={INPUT_CLS}
                  value={settingsForm.rollup_weighting}
                  onChange={(e) =>
                    setSettingsDraft({
                      ...settingsForm,
                      rollup_weighting: e.target.value as "credits" | "equal",
                    })
                  }
                >
                  <option value="credits">Credit-weighted</option>
                  <option value="equal">Equal-weighted</option>
                </select>
              </Field>
            </div>

            <div className="pt-2">
              <Button type="submit" loading={savingSettings}>
                Save settings
              </Button>
            </div>
          </form>
        )}
      </div>

      {/* Add Programme Modal */}
      <Modal open={progOpen} title="Add programme" onClose={() => setProgOpen(false)}>
        <form onSubmit={(e) => void createProgramme(e)} className="space-y-4">
          <Field label="Programme name">
            <input
              required
              className={INPUT_CLS}
              value={progForm.name}
              onChange={(e) => setProgForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="B.E. Information Technology"
            />
          </Field>
          <div className="grid grid-cols-3 gap-3">
            <Field label="Level">
              <select
                className={INPUT_CLS}
                value={progForm.level}
                onChange={(e) =>
                  setProgForm((p) => ({ ...p, level: e.target.value as "UG" | "PG" }))
                }
              >
                <option value="UG">UG</option>
                <option value="PG">PG</option>
              </select>
            </Field>
            <Field label="Duration (yrs)">
              <input
                required
                type="number"
                min={1}
                max={6}
                className={INPUT_CLS}
                value={progForm.duration_years}
                onChange={(e) => setProgForm((p) => ({ ...p, duration_years: e.target.value }))}
              />
            </Field>
            <Field label="Intake">
              <input
                type="number"
                className={INPUT_CLS}
                value={progForm.intake}
                onChange={(e) => setProgForm((p) => ({ ...p, intake: e.target.value }))}
              />
            </Field>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setProgOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={savingProg}>
              Create programme
            </Button>
          </div>
        </form>
      </Modal>

      {/* PO Modal */}
      <Modal
        open={poOpen}
        title={editingPo ? `Edit ${editingPo.code}` : "Add Program Outcome"}
        onClose={() => setPoOpen(false)}
      >
        <form onSubmit={(e) => void savePo(e)} className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <Field label="Code">
              <input
                required
                className={INPUT_CLS}
                value={poForm.code}
                onChange={(e) => setPoForm((p) => ({ ...p, code: e.target.value.toUpperCase() }))}
                placeholder="PO13"
              />
            </Field>
            <div className="col-span-2">
              <Field label="Title">
                <input
                  required
                  className={INPUT_CLS}
                  value={poForm.title}
                  onChange={(e) => setPoForm((p) => ({ ...p, title: e.target.value }))}
                />
              </Field>
            </div>
          </div>
          <Field label="Description">
            <textarea
              required
              rows={3}
              className={TEXTAREA_CLS}
              value={poForm.description}
              onChange={(e) => setPoForm((p) => ({ ...p, description: e.target.value }))}
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setPoOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </Modal>

      {/* PSO Modal */}
      <Modal
        open={psoOpen}
        title={editingPso ? `Edit ${editingPso.code}` : "Add Program Specific Outcome"}
        onClose={() => setPsoOpen(false)}
      >
        <form onSubmit={(e) => void savePso(e)} className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <Field label="Code">
              <input
                required
                className={INPUT_CLS}
                value={psoForm.code}
                onChange={(e) => setPsoForm((p) => ({ ...p, code: e.target.value.toUpperCase() }))}
                placeholder="PSO1"
              />
            </Field>
            <div className="col-span-2">
              <Field label="Title">
                <input
                  required
                  className={INPUT_CLS}
                  value={psoForm.title}
                  onChange={(e) => setPsoForm((p) => ({ ...p, title: e.target.value }))}
                />
              </Field>
            </div>
          </div>
          <Field label="Description">
            <textarea
              required
              rows={3}
              className={TEXTAREA_CLS}
              value={psoForm.description}
              onChange={(e) => setPsoForm((p) => ({ ...p, description: e.target.value }))}
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setPsoOpen(false)}>
              Cancel
            </Button>
            <Button type="submit">Save</Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

