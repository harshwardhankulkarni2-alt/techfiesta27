import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import {
  apiRequest,
  ApiError,
  type AcademicYear,
  type AssignmentItem,
  type AuditLogItem,
  type BloomLevel,
  type InviteResponse,
  type Programme,
  type SubjectDetail,
  type SubjectItem,
  type TeacherListItem,
} from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import {
  Button,
  EmptyState,
  Field,
  formatDate,
  formatDateTime,
  INPUT_CLS,
  InviteLinkBox,
  Modal,
  PageHeader,
  StatusBadge,
  TEXTAREA_CLS,
  useToast,
} from "../../components/ui/primitives";
import { AuditLogView } from "../shared/AuditLogView";

// ── /hod/teachers ──
export function HodTeachersPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["hod-teachers"],
    queryFn: () => apiRequest<TeacherListItem[]>("/hod/teachers"),
    staleTime: 0,
    refetchInterval: 4_000,
    refetchOnWindowFocus: true,
  });

  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [generated, setGenerated] = useState<InviteResponse | null>(null);

  const sendInvite = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const resp = await apiRequest<InviteResponse>("/hod/teachers/invite", {
        method: "POST",
        body: JSON.stringify({ email, full_name: name || null }),
      });
      setGenerated(resp);
      setOpen(false);
      setEmail("");
      setName("");
      await qc.invalidateQueries({ queryKey: ["hod-teachers"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast("Teacher invite link generated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not invite teacher.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const resend = async (inviteId: string) => {
    try {
      const resp = await apiRequest<InviteResponse>(`/hod/invites/${inviteId}/resend`, {
        method: "POST",
      });
      setGenerated(resp);
      await qc.invalidateQueries({ queryKey: ["hod-teachers"] });
      pushToast("New invite link generated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not resend invite.", "error");
    }
  };

  const revoke = async (inviteId: string) => {
    try {
      await apiRequest(`/hod/invites/${inviteId}/revoke`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["hod-teachers"] });
      pushToast("Invite revoked.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not revoke invite.", "error");
    }
  };

  const deactivate = async (teacherId: string) => {
    try {
      await apiRequest(`/hod/teachers/${teacherId}/deactivate`, { method: "PATCH" });
      await qc.invalidateQueries({ queryKey: ["hod-teachers"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast("Teacher deactivated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not deactivate teacher.", "error");
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Teachers" }]}>
      <PageHeader
        title="Teachers"
        description="Invite department faculty and track onboarding and assigned subjects."
        actions={
          <Button onClick={() => setOpen(true)}>
            <Plus className="w-4 h-4" /> Invite teacher
          </Button>
        }
      />

      <div className="mt-6 space-y-4">
        {generated?.invite_link && (
          <InviteLinkBox
            link={generated.invite_link}
            email={generated.email}
            expiresAt={generated.expires_at}
            emailNote={generated.email_note}
          />
        )}

        {query.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading faculty…</div>
        ) : !query.data?.length ? (
          <EmptyState
            title="No teachers yet"
            description="Invite faculty members to start assigning subjects."
            action={<Button onClick={() => setOpen(true)}>Invite teacher</Button>}
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th className="w-36">Status</th>
                  <th className="w-28">Subjects</th>
                  <th className="w-48">Actions</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((t, idx) => (
                  <tr
                    key={t.id ?? t.invite_id ?? idx}
                    onClick={() => {
                      if (t.id) navigate(`/hod/teachers/${t.id}`);
                    }}
                    className={t.id ? "cursor-pointer" : ""}
                  >
                    <td className="font-medium">{t.full_name ?? "—"}</td>
                    <td className="font-mono text-[12px] text-ink-soft">{t.email}</td>
                    <td>
                      <StatusBadge status={t.status} />
                      {t.expires_at && t.status === "invite_pending" && (
                        <div className="text-[10px] text-ink-faint mt-0.5">
                          Expires {formatDate(t.expires_at)}
                        </div>
                      )}
                    </td>
                    <td className="font-mono tabular-nums">
                      {t.id ? t.assigned_subjects_count : "—"}
                    </td>
                    <td onClick={(e) => e.stopPropagation()}>
                      {t.invite_id &&
                      (t.status === "invite_pending" || t.status === "invite_expired") ? (
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void resend(t.invite_id!)}
                          >
                            Resend
                          </Button>
                          {t.status === "invite_pending" && (
                            <Button
                              size="sm"
                              variant="danger"
                              onClick={() => void revoke(t.invite_id!)}
                            >
                              Revoke
                            </Button>
                          )}
                        </div>
                      ) : t.id && t.status === "active" ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void deactivate(t.id!)}
                        >
                          Deactivate
                        </Button>
                      ) : (
                        <span className="text-[12px] text-ink-faint">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal open={open} title="Invite teacher" onClose={() => setOpen(false)}>
        <form onSubmit={(e) => void sendInvite(e)} className="space-y-4">
          <Field label="Full name">
            <input
              required
              className={INPUT_CLS}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Prof. Anita Joshi"
            />
          </Field>
          <Field label="Institutional email">
            <input
              required
              type="email"
              className={INPUT_CLS}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="anita.joshi@pict.edu"
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              Generate invite link
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// ── /hod/teachers/:id ──
export function HodTeacherDetailPage() {
  const { id } = useParams<{ id: string }>();
  const query = useQuery({
    queryKey: ["hod-teacher", id],
    queryFn: () =>
      apiRequest<{
        id: string;
        full_name: string;
        email: string;
        designation: string | null;
        employee_id: string | null;
        is_active: boolean;
        assignments: AssignmentItem[];
        recent_audit: AuditLogItem[];
      }>(`/hod/teachers/${id}`),
    enabled: Boolean(id),
  });

  const t = query.data;
  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/hod" },
        { label: "Teachers", to: "/hod/teachers" },
        { label: t?.full_name ?? "Teacher" },
      ]}
    >
      {query.isLoading || !t ? (
        <div className="text-[13px] text-ink-soft">Loading teacher…</div>
      ) : (
        <div className="space-y-6">
          <PageHeader
            title={t.full_name}
            description={`${t.email}${t.designation ? ` · ${t.designation}` : ""}`}
            actions={
              <Link to={`/hod/assignments?teacher=${t.id}`}>
                <Button>Assign a subject</Button>
              </Link>
            }
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="space-y-3">
              <h2 className="text-[18px] font-semibold text-navy">Assigned Subjects</h2>
              {!t.assignments.length ? (
                <EmptyState
                  title="No subjects assigned"
                  description="Assign a subject from the assignments screen."
                  action={
                    <Link to={`/hod/assignments?teacher=${t.id}`}>
                      <Button size="sm">Assign subject</Button>
                    </Link>
                  }
                />
              ) : (
                <div className="border border-rule rounded overflow-x-auto bg-surface">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th>Code</th>
                        <th>Subject</th>
                        <th>Year / Div</th>
                      </tr>
                    </thead>
                    <tbody>
                      {t.assignments.map((a) => (
                        <tr key={a.id}>
                          <td className="font-mono text-navy">
                            <Link to={`/hod/subjects/${a.subject_id}`} className="hover:underline">
                              {a.subject_code}
                            </Link>
                          </td>
                          <td>{a.subject_name}</td>
                          <td className="font-mono text-[12px]">
                            {a.academic_year_label} · {a.division}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="space-y-3">
              <h2 className="text-[18px] font-semibold text-navy">Recent Activity</h2>
              <div className="border border-rule rounded bg-surface divide-y divide-rule">
                {!t.recent_audit.length ? (
                  <div className="p-4 text-[13px] text-ink-soft">No activity recorded yet.</div>
                ) : (
                  t.recent_audit.map((row) => (
                    <div key={row.id} className="p-3 text-[12px] flex justify-between gap-3">
                      <span className="font-mono text-navy">{row.action}</span>
                      <span className="text-ink-faint">{formatDateTime(row.created_at)}</span>
                    </div>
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

// ── /hod/subjects ──
export function HodSubjectsPage() {
  const navigate = useNavigate();
  const [semester, setSemester] = useState("");
  const [programmeId, setProgrammeId] = useState("");

  const progsQuery = useQuery({
    queryKey: ["hod-programmes"],
    queryFn: () => apiRequest<Programme[]>("/hod/programmes"),
  });
  const subjectsQuery = useQuery({
    queryKey: ["hod-subjects", semester, programmeId],
    queryFn: () => {
      const p = new URLSearchParams();
      if (semester) p.set("semester", semester);
      if (programmeId) p.set("programme_id", programmeId);
      const qs = p.toString();
      return apiRequest<SubjectItem[]>(`/hod/subjects${qs ? `?${qs}` : ""}`);
    },
  });

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Subjects" }]}>
      <PageHeader
        title="Subjects"
        description="Manage department courses, draft Course Outcomes, and teacher assignments."
        actions={
          <Link to="/hod/subjects/new">
            <Button>
              <Plus className="w-4 h-4" /> Create subject
            </Button>
          </Link>
        }
      />

      <div className="mt-6 space-y-4">
        <div className="flex flex-wrap gap-3">
          <select
            className={`${INPUT_CLS} max-w-[160px]`}
            value={semester}
            onChange={(e) => setSemester(e.target.value)}
            aria-label="Filter by semester"
          >
            <option value="">All semesters</option>
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
              <option key={s} value={s}>
                Semester {s}
              </option>
            ))}
          </select>
          <select
            className={`${INPUT_CLS} max-w-xs`}
            value={programmeId}
            onChange={(e) => setProgrammeId(e.target.value)}
            aria-label="Filter by programme"
          >
            <option value="">All programmes</option>
            {(progsQuery.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        {subjectsQuery.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading subjects…</div>
        ) : !subjectsQuery.data?.length ? (
          <EmptyState
            title="No subjects found"
            description="Create a subject to assign it to a faculty member."
            action={
              <Link to="/hod/subjects/new">
                <Button>Create subject</Button>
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
                  <th>Programme</th>
                  <th>Faculty</th>
                  <th className="w-20">COs</th>
                </tr>
              </thead>
              <tbody>
                {subjectsQuery.data.map((s) => (
                  <tr
                    key={s.id}
                    onClick={() => navigate(`/hod/subjects/${s.id}`)}
                    className="cursor-pointer"
                  >
                    <td className="font-mono font-medium text-navy">{s.code}</td>
                    <td className="font-medium">{s.name}</td>
                    <td className="font-mono tabular-nums">{s.semester}</td>
                    <td className="text-[12px] text-ink-soft">{s.programme_name}</td>
                    <td>
                      {s.assigned_teacher_name ? (
                        s.assigned_teacher_name
                      ) : (
                        <StatusBadge status="not_invited" label="Unassigned" />
                      )}
                    </td>
                    <td className="font-mono tabular-nums">{s.co_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}

// ── /hod/subjects/new ──
export function HodSubjectCreatePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const progsQuery = useQuery({
    queryKey: ["hod-programmes"],
    queryFn: () => apiRequest<Programme[]>("/hod/programmes"),
  });
  const bloomsQuery = useQuery({
    queryKey: ["shared-blooms"],
    queryFn: () => apiRequest<BloomLevel[]>("/shared/blooms"),
  });

  const [form, setForm] = useState({
    programme_id: "",
    code: "",
    name: "",
    semester: "5",
    year_of_study: "3",
    credits: "3",
    theory_practical: "theory" as "theory" | "practical" | "both",
    syllabus_summary: "",
  });
  const [draftCos, setDraftCos] = useState<Array<{ statement: string; bloom_level: number }>>([]);
  const [submitting, setSubmitting] = useState(false);

  const effectiveProgId = form.programme_id || progsQuery.data?.[0]?.id || "";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!effectiveProgId) {
      pushToast("Create a programme in Department Setup first.", "error");
      return;
    }
    setSubmitting(true);
    try {
      const created = await apiRequest<SubjectDetail>("/hod/subjects", {
        method: "POST",
        body: JSON.stringify({
          programme_id: effectiveProgId,
          code: form.code,
          name: form.name,
          semester: Number(form.semester),
          year_of_study: Number(form.year_of_study),
          credits: Number(form.credits),
          theory_practical: form.theory_practical,
          syllabus_summary: form.syllabus_summary || null,
          draft_cos: draftCos
            .filter((c) => c.statement.trim().length >= 5)
            .map((c, idx) => ({
              code: `CO${idx + 1}`,
              statement: c.statement.trim(),
              bloom_level: c.bloom_level,
            })),
        }),
      });
      await qc.invalidateQueries({ queryKey: ["hod-subjects"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast(`Subject ${created.code} created. Now assign a teacher.`);
      navigate(`/hod/subjects/${created.id}`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not create subject.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/hod" },
        { label: "Subjects", to: "/hod/subjects" },
        { label: "Create subject" },
      ]}
    >
      <PageHeader
        title="Create Subject"
        description="Define course details and optionally draft initial Course Outcomes."
      />

      {!progsQuery.isLoading && !progsQuery.data?.length ? (
        <div className="mt-6">
          <EmptyState
            title="No programme available"
            description="Create a programme under Department Setup before adding subjects."
            action={
              <Link to="/hod/setup">
                <Button>Open Department Setup</Button>
              </Link>
            }
          />
        </div>
      ) : (
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="mt-6 bg-surface border border-rule rounded p-6 max-w-3xl space-y-5"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Programme">
              <select
                required
                className={INPUT_CLS}
                value={effectiveProgId}
                onChange={(e) => setForm((p) => ({ ...p, programme_id: e.target.value }))}
              >
                {(progsQuery.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Course code">
              <input
                required
                className={INPUT_CLS}
                value={form.code}
                onChange={(e) => setForm((p) => ({ ...p, code: e.target.value.toUpperCase() }))}
                placeholder="IT301"
              />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Subject name">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.name}
                  onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
                  placeholder="Database Management Systems"
                />
              </Field>
            </div>
            <Field label="Semester">
              <select
                className={INPUT_CLS}
                value={form.semester}
                onChange={(e) => setForm((p) => ({ ...p, semester: e.target.value }))}
              >
                {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
                  <option key={s} value={s}>
                    Semester {s}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Year of study">
              <select
                className={INPUT_CLS}
                value={form.year_of_study}
                onChange={(e) => setForm((p) => ({ ...p, year_of_study: e.target.value }))}
              >
                {[1, 2, 3, 4].map((y) => (
                  <option key={y} value={y}>
                    Year {y}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Credits">
              <input
                type="number"
                step="0.5"
                min="0.5"
                className={INPUT_CLS}
                value={form.credits}
                onChange={(e) => setForm((p) => ({ ...p, credits: e.target.value }))}
              />
            </Field>
            <Field label="Delivery type">
              <select
                className={INPUT_CLS}
                value={form.theory_practical}
                onChange={(e) =>
                  setForm((p) => ({
                    ...p,
                    theory_practical: e.target.value as "theory" | "practical" | "both",
                  }))
                }
              >
                <option value="theory">Theory</option>
                <option value="practical">Practical</option>
                <option value="both">Theory + Practical</option>
              </select>
            </Field>
          </div>

          <Field label="Syllabus summary (optional)">
            <textarea
              rows={2}
              className={TEXTAREA_CLS}
              value={form.syllabus_summary}
              onChange={(e) => setForm((p) => ({ ...p, syllabus_summary: e.target.value }))}
            />
          </Field>

          <div className="border-t border-rule pt-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="label-caps">Draft Course Outcomes (optional)</span>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => setDraftCos((prev) => [...prev, { statement: "", bloom_level: 3 }])}
              >
                <Plus className="w-3.5 h-3.5" /> Add draft CO
              </Button>
            </div>
            {draftCos.map((co, idx) => (
              <div key={idx} className="flex items-start gap-2">
                <span className="font-mono text-[12px] text-navy w-10 pt-2">CO{idx + 1}</span>
                <input
                  className={`${INPUT_CLS} flex-1`}
                  placeholder="CO statement (minimum 5 characters)"
                  value={co.statement}
                  onChange={(e) =>
                    setDraftCos((prev) =>
                      prev.map((row, i) => (i === idx ? { ...row, statement: e.target.value } : row)),
                    )
                  }
                />
                <select
                  className={`${INPUT_CLS} w-36`}
                  value={co.bloom_level}
                  onChange={(e) =>
                    setDraftCos((prev) =>
                      prev.map((row, i) =>
                        i === idx ? { ...row, bloom_level: Number(e.target.value) } : row,
                      ),
                    )
                  }
                >
                  {(bloomsQuery.data ?? []).map((b) => (
                    <option key={b.level} value={b.level}>
                      L{b.level} {b.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  aria-label={`Remove CO${idx + 1}`}
                  onClick={() => setDraftCos((prev) => prev.filter((_, i) => i !== idx))}
                  className="p-2 text-ink-faint hover:text-bad"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => navigate("/hod/subjects")}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              Create subject
            </Button>
          </div>
        </form>
      )}
    </AppShell>
  );
}

// ── /hod/subjects/:id ──
export function HodSubjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["hod-subject", id],
    queryFn: () => apiRequest<SubjectDetail>(`/hod/subjects/${id}`),
    enabled: Boolean(id),
  });
  const teachersQuery = useQuery({
    queryKey: ["hod-teachers"],
    queryFn: () => apiRequest<TeacherListItem[]>("/hod/teachers"),
    staleTime: 0,
    refetchOnMount: "always",
  });
  const yearsQuery = useQuery({
    queryKey: ["shared-academic-years"],
    queryFn: () => apiRequest<AcademicYear[]>("/shared/academic-years"),
  });

  const [assignOpen, setAssignOpen] = useState(false);
  const [teacherId, setTeacherId] = useState("");
  const [yearId, setYearId] = useState("");
  const [division, setDivision] = useState("A");
  const [assigning, setAssigning] = useState(false);

  const activeTeachers = (teachersQuery.data ?? []).filter((t) => t.id && t.status === "active");
  const defaultYearId =
    yearId || yearsQuery.data?.find((y) => y.is_current)?.id || yearsQuery.data?.[0]?.id || "";
  const defaultTeacherId = teacherId || activeTeachers[0]?.id || "";

  const handleAssign = async (e: FormEvent) => {
    e.preventDefault();
    if (!id || !defaultTeacherId || !defaultYearId) return;
    setAssigning(true);
    try {
      await apiRequest(`/hod/subjects/${id}/assign`, {
        method: "POST",
        body: JSON.stringify({
          teacher_user_id: defaultTeacherId,
          academic_year_id: defaultYearId,
          division,
        }),
      });
      setAssignOpen(false);
      await qc.invalidateQueries({ queryKey: ["hod-subject", id] });
      await qc.invalidateQueries({ queryKey: ["hod-subjects"] });
      await qc.invalidateQueries({ queryKey: ["hod-assignments"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast("Subject assigned to teacher.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not assign subject.", "error");
    } finally {
      setAssigning(false);
    }
  };

  const subj = query.data;
  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/hod" },
        { label: "Subjects", to: "/hod/subjects" },
        { label: subj?.code ?? "Subject" },
      ]}
    >
      {query.isLoading || !subj ? (
        <div className="text-[13px] text-ink-soft">Loading subject…</div>
      ) : (
        <div className="space-y-6">
          <PageHeader
            title={`${subj.code} · ${subj.name}`}
            description={`${subj.programme_name} · Semester ${subj.semester} · ${subj.credits} credits`}
            actions={
              <Button onClick={() => setAssignOpen(true)}>
                {subj.assignments.length ? "Change / add assignment" : "Assign teacher"}
              </Button>
            }
          />

          {!subj.assignments.length && (
            <div className="px-4 py-3 bg-[#faf4e4] border border-gold/50 rounded text-[13px] text-[#5e460d]">
              No teacher assigned yet. Assign a faculty member so they can begin OBE workflows.
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-surface border border-rule rounded p-5 space-y-3">
              <h2 className="font-serif text-[18px] font-semibold text-navy">Assignments</h2>
              {!subj.assignments.length ? (
                <p className="text-[13px] text-ink-soft">No active assignments.</p>
              ) : (
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th>Faculty</th>
                      <th>Year</th>
                      <th>Division</th>
                    </tr>
                  </thead>
                  <tbody>
                    {subj.assignments.map((a) => (
                      <tr key={a.id}>
                        <td className="font-medium">{a.teacher_name}</td>
                        <td className="font-mono text-[12px]">{a.academic_year_label}</td>
                        <td className="font-mono text-[12px]">{a.division}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            <section className="bg-surface border border-rule rounded p-5 space-y-3">
              <h2 className="font-serif text-[18px] font-semibold text-navy">
                Course Outcomes ({subj.course_outcomes.length})
              </h2>
              {!subj.course_outcomes.length ? (
                <p className="text-[13px] text-ink-soft">
                  No Course Outcomes drafted yet. The assigned teacher will define them.
                </p>
              ) : (
                <ul className="divide-y divide-rule text-[13px]">
                  {subj.course_outcomes.map((co) => (
                    <li key={co.id} className="py-2.5 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-medium text-navy">{co.code}</span>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[11px] text-ink-faint">
                            L{co.bloom_level}
                          </span>
                          <StatusBadge status={co.status} />
                        </div>
                      </div>
                      <p className="text-ink-soft">{co.statement}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      )}

      <Modal open={assignOpen} title="Assign teacher" onClose={() => setAssignOpen(false)}>
        {!activeTeachers.length ? (
          <div className="space-y-4 text-[13px]">
            <p className="text-ink-soft">
              No active teachers are available yet. Invite a teacher and wait for them to accept
              their invitation.
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setAssignOpen(false)}>
                Close
              </Button>
              <Link to="/hod/teachers">
                <Button>Go to Teachers</Button>
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={(e) => void handleAssign(e)} className="space-y-4">
            <Field label="Teacher">
              <select
                required
                className={INPUT_CLS}
                value={defaultTeacherId}
                onChange={(e) => setTeacherId(e.target.value)}
              >
                {activeTeachers.map((t) => (
                  <option key={t.id!} value={t.id!}>
                    {t.full_name} ({t.email})
                  </option>
                ))}
              </select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Academic year">
                <select
                  required
                  className={INPUT_CLS}
                  value={defaultYearId}
                  onChange={(e) => setYearId(e.target.value)}
                >
                  {(yearsQuery.data ?? []).map((y) => (
                    <option key={y.id} value={y.id}>
                      {y.label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Division">
                <input
                  required
                  className={INPUT_CLS}
                  value={division}
                  onChange={(e) => setDivision(e.target.value)}
                  placeholder="A"
                />
              </Field>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setAssignOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={assigning}>
                Save assignment
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </AppShell>
  );
}

// ── /hod/assignments ──
export function HodAssignmentsPage() {
  const [searchParams] = useSearchParams();
  const teacherFilter = searchParams.get("teacher") ?? "";
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const subjectsQuery = useQuery({
    queryKey: ["hod-subjects"],
    queryFn: () => apiRequest<SubjectItem[]>("/hod/subjects"),
  });
  const assignmentsQuery = useQuery({
    queryKey: ["hod-assignments", teacherFilter],
    queryFn: () => {
      const qs = teacherFilter ? `?teacher_id=${teacherFilter}` : "";
      return apiRequest<AssignmentItem[]>(`/hod/assignments${qs}`);
    },
  });
  const teachersQuery = useQuery({
    queryKey: ["hod-teachers"],
    queryFn: () => apiRequest<TeacherListItem[]>("/hod/teachers"),
    staleTime: 0,
    refetchOnMount: "always",
  });
  const yearsQuery = useQuery({
    queryKey: ["shared-academic-years"],
    queryFn: () => apiRequest<AcademicYear[]>("/shared/academic-years"),
  });

  const [assignModalSubject, setAssignModalSubject] = useState<SubjectItem | null>(null);
  const [teacherId, setTeacherId] = useState(teacherFilter);
  const [division, setDivision] = useState("A");
  const [saving, setSaving] = useState(false);

  const activeTeachers = (teachersQuery.data ?? []).filter((t) => t.id && t.status === "active");
  const currentYear = yearsQuery.data?.find((y) => y.is_current) ?? yearsQuery.data?.[0];

  const handleAssign = async (e: FormEvent) => {
    e.preventDefault();
    if (!assignModalSubject || !currentYear) return;
    const chosenTeacher = teacherId || activeTeachers[0]?.id;
    if (!chosenTeacher) return;
    setSaving(true);
    try {
      await apiRequest(`/hod/subjects/${assignModalSubject.id}/assign`, {
        method: "POST",
        body: JSON.stringify({
          teacher_user_id: chosenTeacher,
          academic_year_id: currentYear.id,
          division,
        }),
      });
      setAssignModalSubject(null);
      await qc.invalidateQueries({ queryKey: ["hod-assignments"] });
      await qc.invalidateQueries({ queryKey: ["hod-subjects"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast("Assignment saved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save assignment.", "error");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await apiRequest(`/hod/assignments/${id}`, { method: "DELETE" });
      await qc.invalidateQueries({ queryKey: ["hod-assignments"] });
      await qc.invalidateQueries({ queryKey: ["hod-subjects"] });
      await qc.invalidateQueries({ queryKey: ["hod-dashboard"] });
      pushToast("Assignment removed.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not remove assignment.", "error");
    }
  };

  const unassigned = (subjectsQuery.data ?? []).filter((s) => s.assignments_count === 0);

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Assignments" }]}>
      <PageHeader
        title="Subject Assignments"
        description="Assign each subject and division to an active department teacher."
      />

      <div className="mt-6 space-y-6">
        {unassigned.length > 0 && (
          <section className="space-y-2.5">
            <h2 className="text-[18px] font-semibold text-navy">
              Unassigned Subjects ({unassigned.length})
            </h2>
            <div className="border border-gold/50 rounded overflow-x-auto bg-[#fdfaf2]">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th className="w-24">Code</th>
                    <th>Subject</th>
                    <th className="w-20">Sem</th>
                    <th className="w-32">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {unassigned.map((s) => (
                    <tr key={s.id}>
                      <td className="font-mono font-medium text-navy">{s.code}</td>
                      <td className="font-medium">{s.name}</td>
                      <td className="font-mono tabular-nums">{s.semester}</td>
                      <td>
                        <Button
                          size="sm"
                          onClick={() => {
                            setTeacherId(teacherFilter || activeTeachers[0]?.id || "");
                            setAssignModalSubject(s);
                          }}
                        >
                          Assign
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-[18px] font-semibold text-navy">Active Assignments</h2>
            {teacherFilter && (
              <Link to="/hod/assignments" className="text-[12px] text-maroon underline">
                Clear teacher filter
              </Link>
            )}
          </div>
          {!(assignmentsQuery.data?.length ?? 0) ? (
            <EmptyState
              title="No active assignments"
              description="Assign a subject above to get started."
            />
          ) : (
            <div className="border border-rule rounded overflow-x-auto bg-surface">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th className="w-24">Code</th>
                    <th>Subject</th>
                    <th>Faculty</th>
                    <th className="w-28">Year</th>
                    <th className="w-20">Div</th>
                    <th className="w-28">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {(assignmentsQuery.data ?? []).map((a) => (
                    <tr key={a.id}>
                      <td className="font-mono text-navy">
                        <Link to={`/hod/subjects/${a.subject_id}`} className="hover:underline">
                          {a.subject_code}
                        </Link>
                      </td>
                      <td className="font-medium">{a.subject_name}</td>
                      <td>{a.teacher_name}</td>
                      <td className="font-mono text-[12px]">{a.academic_year_label}</td>
                      <td className="font-mono text-[12px]">{a.division}</td>
                      <td>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => void remove(a.id)}
                        >
                          Remove
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <Modal
        open={Boolean(assignModalSubject)}
        title={`Assign ${assignModalSubject?.code ?? ""}`}
        onClose={() => setAssignModalSubject(null)}
      >
        {!activeTeachers.length ? (
          <div className="space-y-4 text-[13px]">
            <p className="text-ink-soft">No active teachers found. Invite faculty first.</p>
            <Link to="/hod/teachers">
              <Button>Go to Teachers</Button>
            </Link>
          </div>
        ) : (
          <form onSubmit={(e) => void handleAssign(e)} className="space-y-4">
            <Field label="Teacher">
              <select
                required
                className={INPUT_CLS}
                value={teacherId || activeTeachers[0]?.id || ""}
                onChange={(e) => setTeacherId(e.target.value)}
              >
                {activeTeachers.map((t) => (
                  <option key={t.id!} value={t.id!}>
                    {t.full_name} ({t.email})
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Division">
              <input
                required
                className={INPUT_CLS}
                value={division}
                onChange={(e) => setDivision(e.target.value)}
              />
            </Field>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setAssignModalSubject(null)}>
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                Assign
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </AppShell>
  );
}

// ── /hod/audit ──
export function HodAuditPage() {
  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Audit Log" }]}>
      <PageHeader
        title="Department Audit Log"
        description="Immutable log of faculty invites, setup updates, and subject assignments."
      />
      <div className="mt-6">
        <AuditLogView endpoint="/hod/audit-logs" queryKey="hod-audit" />
      </div>
    </AppShell>
  );
}

