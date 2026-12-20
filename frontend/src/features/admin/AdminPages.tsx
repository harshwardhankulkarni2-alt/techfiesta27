import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  apiRequest,
  ApiError,
  type AcademicYear,
  type ActionItem,
  type AdminInviteListItem,
  type DepartmentSummary,
  type Institution,
  type InviteResponse,
  type Programme,
} from "../../api/client";
import { roleLabel } from "../../auth/AuthProvider";
import { AppShell } from "../../components/layout/AppShell";
import {
  Button,
  EmptyState,
  Field,
  formatDate,
  INPUT_CLS,
  InviteLinkBox,
  Modal,
  PageHeader,
  StatusBadge,
  useToast,
} from "../../components/ui/primitives";
import { AuditLogView } from "../shared/AuditLogView";

interface AdminDashboardData {
  institution: Institution | null;
  current_academic_year: AcademicYear | null;
  kpis: {
    departments: number;
    hods_active: number;
    teachers_active: number;
    subjects_total: number;
  };
  departments: DepartmentSummary[];
  action_items: ActionItem[];
}

interface DepartmentDetail extends DepartmentSummary {
  programmes: Programme[];
}

// ── /admin ──
export function AdminDashboardPage() {
  const navigate = useNavigate();
  const query = useQuery({
    queryKey: ["admin-dashboard"],
    queryFn: () => apiRequest<AdminDashboardData>("/admin/dashboard"),
    staleTime: 0,
    refetchInterval: 5_000,
  });

  const d = query.data;

  return (
    <AppShell breadcrumbs={[{ label: "Overview" }]}>
      <PageHeader
        title={d?.institution?.name ?? "Institution Overview"}
        description={
          d?.current_academic_year
            ? `${d.institution?.city ?? ""} · Academic Year ${d.current_academic_year.label}`
            : "Institution-wide departments, Heads of Department, and onboarding status."
        }
        actions={
          <Link to="/admin/departments">
            <Button variant="secondary">Manage departments</Button>
          </Link>
        }
      />

      {query.isLoading ? (
        <div className="mt-6 text-[13px] text-ink-soft">Loading dashboard…</div>
      ) : query.isError || !d ? (
        <div className="mt-6 p-4 bg-surface border border-rule rounded text-[13px] text-bad">
          Could not load institution dashboard.
        </div>
      ) : (
        <div className="mt-6 space-y-7">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Link
              to="/admin/departments"
              className="bg-surface border border-rule hover:border-navy rounded p-4 transition-colors"
            >
              <div className="label-caps">Departments</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.departments}
              </div>
            </Link>
            <div className="bg-surface border border-rule rounded p-4">
              <div className="label-caps">Active HoDs</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.hods_active} / {d.kpis.departments}
              </div>
            </div>
            <div className="bg-surface border border-rule rounded p-4">
              <div className="label-caps">Active Teachers</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.teachers_active}
              </div>
            </div>
            <div className="bg-surface border border-rule rounded p-4">
              <div className="label-caps">Subjects Created</div>
              <div className="font-serif text-[28px] font-semibold text-navy mt-1 tabular-nums">
                {d.kpis.subjects_total}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <section className="lg:col-span-2">
              <h2 className="text-[20px] font-semibold text-navy mb-3">Departments</h2>
              {!d.departments.length ? (
                <EmptyState
                  title="No departments yet"
                  description="Create departments first so you can invite Heads of Department."
                  action={
                    <Link to="/admin/departments">
                      <Button>Add department</Button>
                    </Link>
                  }
                />
              ) : (
                <div className="border border-rule rounded overflow-x-auto bg-surface">
                  <table className="ledger-table">
                    <thead>
                      <tr>
                        <th className="w-20">Code</th>
                        <th>Department</th>
                        <th>HoD</th>
                        <th className="w-24">Teachers</th>
                        <th className="w-24">Subjects</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.departments.map((dept) => (
                        <tr
                          key={dept.id}
                          onClick={() => navigate(`/admin/departments/${dept.id}`)}
                          className="cursor-pointer"
                        >
                          <td className="font-mono font-medium text-navy">{dept.code}</td>
                          <td className="font-medium">{dept.name}</td>
                          <td>
                            {dept.hod_status === "active" ? (
                              <span>{dept.hod_name}</span>
                            ) : (
                              <StatusBadge status={dept.hod_status} />
                            )}
                          </td>
                          <td className="font-mono tabular-nums">{dept.teachers_count}</td>
                          <td className="font-mono tabular-nums">{dept.subjects_count}</td>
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
                    All departments have active Heads of Department.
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

// ── /admin/institution ──
export function AdminInstitutionPage() {
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const instQuery = useQuery({
    queryKey: ["admin-institution"],
    queryFn: () => apiRequest<Institution>("/admin/institution"),
  });
  const yearsQuery = useQuery({
    queryKey: ["admin-academic-years"],
    queryFn: () => apiRequest<AcademicYear[]>("/admin/academic-years"),
  });

  const [draft, setDraft] = useState<Partial<Institution> | null>(null);
  const [saving, setSaving] = useState(false);

  const [yearOpen, setYearOpen] = useState(false);
  const [yearForm, setYearForm] = useState({ label: "", start_date: "", end_date: "" });
  const [creatingYear, setCreatingYear] = useState(false);

  const form = draft ?? instQuery.data;

  const saveInstitution = async (e: FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    try {
      await apiRequest("/admin/institution", {
        method: "PATCH",
        body: JSON.stringify({
          name: form.name,
          short_name: form.short_name,
          city: form.city,
          state: form.state,
          affiliating_university: form.affiliating_university,
          established_year: form.established_year ? Number(form.established_year) : null,
        }),
      });
      setDraft(null);
      await qc.invalidateQueries({ queryKey: ["admin-institution"] });
      await qc.invalidateQueries({ queryKey: ["admin-dashboard"] });
      pushToast("Institution profile saved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not save changes.", "error");
    } finally {
      setSaving(false);
    }
  };

  const createYear = async (e: FormEvent) => {
    e.preventDefault();
    setCreatingYear(true);
    try {
      await apiRequest("/admin/academic-years", {
        method: "POST",
        body: JSON.stringify(yearForm),
      });
      setYearOpen(false);
      setYearForm({ label: "", start_date: "", end_date: "" });
      await qc.invalidateQueries({ queryKey: ["admin-academic-years"] });
      await qc.invalidateQueries({ queryKey: ["shared-academic-years"] });
      pushToast("Academic year added.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not add academic year.", "error");
    } finally {
      setCreatingYear(false);
    }
  };

  const setCurrentYear = async (id: string) => {
    try {
      await apiRequest(`/admin/academic-years/${id}/set-current`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["admin-academic-years"] });
      await qc.invalidateQueries({ queryKey: ["shared-academic-years"] });
      await qc.invalidateQueries({ queryKey: ["admin-dashboard"] });
      pushToast("Current academic year updated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Failed to switch year.", "error");
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/admin" }, { label: "Institution" }]}>
      <PageHeader
        title="Institution Profile"
        description="Manage institution details and academic year cycles."
      />

      <div className="mt-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form
          onSubmit={(e) => void saveInstitution(e)}
          className="lg:col-span-7 bg-surface border border-rule rounded p-6 space-y-4"
        >
          <h2 className="font-serif text-[18px] font-semibold text-navy">Details</h2>
          {instQuery.isLoading || !form ? (
            <div className="text-[13px] text-ink-soft">Loading institution…</div>
          ) : (
            <>
              <Field label="Institution name">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.name ?? ""}
                  onChange={(e) => setDraft({ ...form, name: e.target.value })}
                />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Short name">
                  <input
                    required
                    className={INPUT_CLS}
                    value={form.short_name ?? ""}
                    onChange={(e) => setDraft({ ...form, short_name: e.target.value })}
                  />
                </Field>
                <Field label="Established year">
                  <input
                    type="number"
                    className={INPUT_CLS}
                    value={form.established_year ?? ""}
                    onChange={(e) =>
                      setDraft({
                        ...form,
                        established_year: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  />
                </Field>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <Field label="City">
                  <input
                    required
                    className={INPUT_CLS}
                    value={form.city ?? ""}
                    onChange={(e) => setDraft({ ...form, city: e.target.value })}
                  />
                </Field>
                <Field label="State">
                  <input
                    required
                    className={INPUT_CLS}
                    value={form.state ?? ""}
                    onChange={(e) => setDraft({ ...form, state: e.target.value })}
                  />
                </Field>
              </div>
              <Field label="Affiliating university">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.affiliating_university ?? ""}
                  onChange={(e) => setDraft({ ...form, affiliating_university: e.target.value })}
                />
              </Field>
              <div className="pt-2">
                <Button type="submit" loading={saving}>
                  Save changes
                </Button>
              </div>
            </>
          )}
        </form>

        <section className="lg:col-span-5 bg-surface border border-rule rounded p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-serif text-[18px] font-semibold text-navy">Academic Years</h2>
            <Button size="sm" onClick={() => setYearOpen(true)}>
              <Plus className="w-3.5 h-3.5" /> Add year
            </Button>
          </div>
          {yearsQuery.isLoading ? (
            <div className="text-[13px] text-ink-soft">Loading years…</div>
          ) : (
            <div className="border border-rule rounded overflow-x-auto">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th>Year</th>
                    <th>Dates</th>
                    <th className="w-28">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {(yearsQuery.data ?? []).map((yr) => (
                    <tr key={yr.id}>
                      <td className="font-mono font-medium text-navy">{yr.label}</td>
                      <td className="text-[12px] text-ink-soft">
                        {formatDate(yr.start_date)} – {formatDate(yr.end_date)}
                      </td>
                      <td>
                        {yr.is_current ? (
                          <StatusBadge status="active" label="Current" />
                        ) : (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void setCurrentYear(yr.id)}
                          >
                            Set current
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <Modal open={yearOpen} title="Add academic year" onClose={() => setYearOpen(false)}>
        <form onSubmit={(e) => void createYear(e)} className="space-y-4">
          <Field label="Label" hint="Example: 2027-28">
            <input
              required
              className={INPUT_CLS}
              value={yearForm.label}
              onChange={(e) => setYearForm((p) => ({ ...p, label: e.target.value }))}
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Start date">
              <input
                required
                type="date"
                className={INPUT_CLS}
                value={yearForm.start_date}
                onChange={(e) => setYearForm((p) => ({ ...p, start_date: e.target.value }))}
              />
            </Field>
            <Field label="End date">
              <input
                required
                type="date"
                className={INPUT_CLS}
                value={yearForm.end_date}
                onChange={(e) => setYearForm((p) => ({ ...p, end_date: e.target.value }))}
              />
            </Field>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setYearOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={creatingYear}>
              Create
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// ── /admin/departments ──
export function AdminDepartmentsPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["admin-departments"],
    queryFn: () => apiRequest<DepartmentSummary[]>("/admin/departments"),
    staleTime: 0,
    refetchInterval: 5_000,
  });

  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [establishedYear, setEstablishedYear] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const created = await apiRequest<DepartmentSummary>("/admin/departments", {
        method: "POST",
        body: JSON.stringify({
          name,
          code,
          established_year: establishedYear ? Number(establishedYear) : null,
        }),
      });
      setOpen(false);
      setName("");
      setCode("");
      setEstablishedYear("");
      await qc.invalidateQueries({ queryKey: ["admin-departments"] });
      await qc.invalidateQueries({ queryKey: ["admin-dashboard"] });
      pushToast(`Department ${created.code} created.`);
      navigate(`/admin/departments/${created.id}`);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not create department.", "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/admin" }, { label: "Departments" }]}>
      <PageHeader
        title="Departments"
        description="Create academic departments and invite one Head of Department per department."
        actions={
          <Button onClick={() => setOpen(true)}>
            <Plus className="w-4 h-4" /> Add department
          </Button>
        }
      />

      <div className="mt-6">
        {query.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading departments…</div>
        ) : !query.data?.length ? (
          <EmptyState
            title="No departments created"
            description="Add your first engineering department to begin onboarding HoDs."
            action={<Button onClick={() => setOpen(true)}>Add department</Button>}
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Code</th>
                  <th>Department</th>
                  <th>Head of Department</th>
                  <th className="w-24">Programmes</th>
                  <th className="w-24">Teachers</th>
                  <th className="w-24">Subjects</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((dept) => (
                  <tr
                    key={dept.id}
                    onClick={() => navigate(`/admin/departments/${dept.id}`)}
                    className="cursor-pointer"
                  >
                    <td className="font-mono font-medium text-navy">{dept.code}</td>
                    <td className="font-medium">{dept.name}</td>
                    <td>
                      {dept.hod_status === "active" ? (
                        <div>
                          <div>{dept.hod_name}</div>
                          <div className="text-[11px] font-mono text-ink-faint">
                            {dept.hod_email}
                          </div>
                        </div>
                      ) : (
                        <StatusBadge status={dept.hod_status} />
                      )}
                    </td>
                    <td className="font-mono tabular-nums">{dept.programmes_count}</td>
                    <td className="font-mono tabular-nums">{dept.teachers_count}</td>
                    <td className="font-mono tabular-nums">{dept.subjects_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal open={open} title="Add department" onClose={() => setOpen(false)}>
        <form onSubmit={(e) => void handleCreate(e)} className="space-y-4">
          <Field label="Department name">
            <input
              required
              className={INPUT_CLS}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Information Technology"
            />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Code" hint="Short code, e.g. IT, CE, ENTC">
              <input
                required
                className={INPUT_CLS}
                value={code}
                onChange={(e) => setCode(e.target.value.toUpperCase())}
                placeholder="IT"
              />
            </Field>
            <Field label="Established year (optional)">
              <input
                type="number"
                className={INPUT_CLS}
                value={establishedYear}
                onChange={(e) => setEstablishedYear(e.target.value)}
              />
            </Field>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting}>
              Create department
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// ── /admin/departments/:id ──
export function AdminDepartmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();

  const query = useQuery({
    queryKey: ["admin-department", id],
    queryFn: () => apiRequest<DepartmentDetail>(`/admin/departments/${id}`),
    enabled: Boolean(id),
    staleTime: 0,
    refetchInterval: 5_000,
  });

  const [inviteOpen, setInviteOpen] = useState(false);
  const [invName, setInvName] = useState("");
  const [invEmail, setInvEmail] = useState("");
  const [invSubmitting, setInvSubmitting] = useState(false);
  const [generatedInvite, setGeneratedInvite] = useState<InviteResponse | null>(null);

  const [editOpen, setEditOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editCode, setEditCode] = useState("");
  const [editSaving, setEditSaving] = useState(false);

  const dept = query.data;

  const sendInvite = async (e: FormEvent) => {
    e.preventDefault();
    if (!dept) return;
    setInvSubmitting(true);
    try {
      const resp = await apiRequest<InviteResponse>(`/admin/departments/${dept.id}/invite-hod`, {
        method: "POST",
        body: JSON.stringify({ email: invEmail, full_name: invName || null }),
      });
      setGeneratedInvite(resp);
      setInviteOpen(false);
      setInvEmail("");
      setInvName("");
      await qc.invalidateQueries({ queryKey: ["admin-department", id] });
      await qc.invalidateQueries({ queryKey: ["admin-departments"] });
      await qc.invalidateQueries({ queryKey: ["admin-invites"] });
      await qc.invalidateQueries({ queryKey: ["admin-dashboard"] });
      pushToast("HoD invite generated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not send invite.", "error");
    } finally {
      setInvSubmitting(false);
    }
  };

  const handleResend = async (inviteId: string) => {
    try {
      const resp = await apiRequest<InviteResponse>(`/admin/invites/${inviteId}/resend`, {
        method: "POST",
      });
      setGeneratedInvite(resp);
      await qc.invalidateQueries({ queryKey: ["admin-department", id] });
      pushToast("New invite link generated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not resend invite.", "error");
    }
  };

  const handleRevoke = async (inviteId: string) => {
    try {
      await apiRequest(`/admin/invites/${inviteId}/revoke`, { method: "POST" });
      setGeneratedInvite(null);
      await qc.invalidateQueries({ queryKey: ["admin-department", id] });
      await qc.invalidateQueries({ queryKey: ["admin-departments"] });
      pushToast("Invite revoked.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not revoke invite.", "error");
    }
  };

  const saveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!dept) return;
    setEditSaving(true);
    try {
      await apiRequest(`/admin/departments/${dept.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: editName, code: editCode }),
      });
      setEditOpen(false);
      await qc.invalidateQueries({ queryKey: ["admin-department", id] });
      await qc.invalidateQueries({ queryKey: ["admin-departments"] });
      pushToast("Department updated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not update department.", "error");
    } finally {
      setEditSaving(false);
    }
  };

  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/admin" },
        { label: "Departments", to: "/admin/departments" },
        { label: dept?.code ?? "Detail" },
      ]}
    >
      {query.isLoading || !dept ? (
        <div className="text-[13px] text-ink-soft">Loading department…</div>
      ) : (
        <div className="space-y-6">
          <PageHeader
            title={`${dept.name} (${dept.code})`}
            description={`Programmes: ${dept.programmes_count} · Teachers: ${dept.teachers_count} · Subjects: ${dept.subjects_count}`}
            actions={
              <Button
                variant="secondary"
                onClick={() => {
                  setEditName(dept.name);
                  setEditCode(dept.code);
                  setEditOpen(true);
                }}
              >
                Edit department
              </Button>
            }
          />

          {generatedInvite?.invite_link && (
            <InviteLinkBox
              link={generatedInvite.invite_link}
              email={generatedInvite.email}
              expiresAt={generatedInvite.expires_at}
              emailNote={generatedInvite.email_note}
            />
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-surface border border-rule rounded p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-serif text-[18px] font-semibold text-navy">
                  Head of Department
                </h2>
                <StatusBadge status={dept.hod_status} />
              </div>

              {dept.hod_status === "active" ? (
                <div className="text-[13px] space-y-1">
                  <div className="font-medium text-ink">{dept.hod_name}</div>
                  <div className="font-mono text-[12px] text-ink-soft">{dept.hod_email}</div>
                </div>
              ) : dept.hod_status === "invite_pending" && dept.pending_invite_id ? (
                <div className="space-y-3 text-[13px]">
                  <div>
                    Invitation sent to{" "}
                    <span className="font-mono text-[12px]">{dept.pending_invite_email}</span>
                    {dept.pending_invite_expires_at && (
                      <span className="text-ink-faint">
                        {" "}
                        (expires {formatDate(dept.pending_invite_expires_at)})
                      </span>
                    )}
                  </div>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleResend(dept.pending_invite_id!)}
                    >
                      Resend (new link)
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => void handleRevoke(dept.pending_invite_id!)}
                    >
                      Revoke
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="space-y-3 text-[13px]">
                  <p className="text-ink-soft">
                    No active HoD assigned. Invite a Head of Department to set up programmes,
                    faculty, and subjects.
                  </p>
                  <Button onClick={() => setInviteOpen(true)}>Invite HoD</Button>
                </div>
              )}
            </section>

            <section className="bg-surface border border-rule rounded p-5 space-y-3">
              <h2 className="font-serif text-[18px] font-semibold text-navy">
                Programmes (Read-only)
              </h2>
              {!dept.programmes.length ? (
                <p className="text-[13px] text-ink-soft">
                  Programmes are configured by the Head of Department after accepting the invite.
                </p>
              ) : (
                <ul className="divide-y divide-rule text-[13px]">
                  {dept.programmes.map((p) => (
                    <li key={p.id} className="py-2 flex items-center justify-between">
                      <span className="font-medium">{p.name}</span>
                      <span className="font-mono text-[12px] text-ink-soft">
                        {p.level} · {p.duration_years} yr
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      )}

      <Modal open={inviteOpen} title="Invite Head of Department" onClose={() => setInviteOpen(false)}>
        <form onSubmit={(e) => void sendInvite(e)} className="space-y-4">
          <Field label="Full name">
            <input
              required
              className={INPUT_CLS}
              value={invName}
              onChange={(e) => setInvName(e.target.value)}
              placeholder="Dr. Rajendra Patwardhan"
            />
          </Field>
          <Field label="Institutional email">
            <input
              required
              type="email"
              className={INPUT_CLS}
              value={invEmail}
              onChange={(e) => setInvEmail(e.target.value)}
              placeholder="hod.it@pict.edu"
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setInviteOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={invSubmitting}>
              Generate invite link
            </Button>
          </div>
        </form>
      </Modal>

      <Modal open={editOpen} title="Edit department" onClose={() => setEditOpen(false)}>
        <form onSubmit={(e) => void saveEdit(e)} className="space-y-4">
          <Field label="Department name">
            <input
              required
              className={INPUT_CLS}
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
            />
          </Field>
          <Field label="Code">
            <input
              required
              className={INPUT_CLS}
              value={editCode}
              onChange={(e) => setEditCode(e.target.value.toUpperCase())}
            />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={editSaving}>
              Save
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

// ── /admin/invites ──
export function AdminInvitesPage() {
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [statusFilter, setStatusFilter] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [generated, setGenerated] = useState<InviteResponse | null>(null);

  const query = useQuery({
    queryKey: ["admin-invites", statusFilter, roleFilter],
    queryFn: () => {
      const p = new URLSearchParams();
      if (statusFilter) p.set("status", statusFilter);
      if (roleFilter) p.set("role", roleFilter);
      const qs = p.toString();
      return apiRequest<AdminInviteListItem[]>(`/admin/invites${qs ? `?${qs}` : ""}`);
    },
    staleTime: 0,
    refetchInterval: 5_000,
  });

  const handleResend = async (id: string) => {
    try {
      const resp = await apiRequest<InviteResponse>(`/admin/invites/${id}/resend`, {
        method: "POST",
      });
      setGenerated(resp);
      await qc.invalidateQueries({ queryKey: ["admin-invites"] });
      pushToast("Invite resent with a fresh link.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not resend invite.", "error");
    }
  };

  const handleRevoke = async (id: string) => {
    try {
      await apiRequest(`/admin/invites/${id}/revoke`, { method: "POST" });
      await qc.invalidateQueries({ queryKey: ["admin-invites"] });
      pushToast("Invite revoked.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not revoke invite.", "error");
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/admin" }, { label: "Invitations" }]}>
      <PageHeader
        title="Invitations"
        description="Track HoD and teacher invitations across all departments."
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

        <div className="flex flex-wrap gap-3">
          <select
            className={`${INPUT_CLS} max-w-[180px]`}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
          >
            <option value="">All statuses</option>
            <option value="pending">Pending</option>
            <option value="accepted">Accepted</option>
            <option value="expired">Expired</option>
            <option value="revoked">Revoked</option>
          </select>
          <select
            className={`${INPUT_CLS} max-w-[180px]`}
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            aria-label="Filter by role"
          >
            <option value="">All roles</option>
            <option value="hod">Head of Department</option>
            <option value="teacher">Faculty</option>
          </select>
        </div>

        <div className="border border-rule rounded overflow-x-auto bg-surface">
          {query.isLoading ? (
            <div className="p-5 text-[13px] text-ink-soft">Loading invitations…</div>
          ) : !query.data?.length ? (
            <div className="p-6 text-[13px] text-ink-soft">No invitations match these filters.</div>
          ) : (
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Department</th>
                  <th>Status</th>
                  <th>Expires</th>
                  <th className="w-48">Actions</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((inv) => (
                  <tr key={inv.id}>
                    <td>
                      <div className="font-mono text-[12px]">{inv.email}</div>
                      {inv.full_name && (
                        <div className="text-[11px] text-ink-faint">{inv.full_name}</div>
                      )}
                    </td>
                    <td className="text-[12px]">{roleLabel(inv.role)}</td>
                    <td>
                      <span className="font-mono text-[12px] text-navy">{inv.department_code}</span>
                    </td>
                    <td>
                      <StatusBadge status={inv.status} />
                    </td>
                    <td className="text-[12px] text-ink-soft">{formatDate(inv.expires_at)}</td>
                    <td>
                      {inv.status === "pending" || inv.status === "expired" ? (
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => void handleResend(inv.id)}
                          >
                            Resend
                          </Button>
                          {inv.status === "pending" && (
                            <Button
                              size="sm"
                              variant="danger"
                              onClick={() => void handleRevoke(inv.id)}
                            >
                              Revoke
                            </Button>
                          )}
                        </div>
                      ) : (
                        <span className="text-[12px] text-ink-faint">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppShell>
  );
}

// ── /admin/audit ──
export function AdminAuditPage() {
  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/admin" }, { label: "Audit Log" }]}>
      <PageHeader
        title="Institution Audit Log"
        description="Immutable record of onboarding, assignments, settings, and access events."
      />
      <div className="mt-6">
        <AuditLogView endpoint="/admin/audit-logs" queryKey="admin-audit" />
      </div>
    </AppShell>
  );
}

