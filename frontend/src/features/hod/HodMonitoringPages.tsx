import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiRequest, ApiError, getStoredToken } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import {
  CoAttainmentBarChart,
  LevelCell,
  PoRadarChart,
} from "../../components/ui/AcademicWidgets";
import {
  Button,
  EmptyState,
  Field,
  formatDateTime,
  PageHeader,
  StatusBadge,
  TEXTAREA_CLS,
  useToast,
} from "../../components/ui/primitives";

async function downloadWithAuth(url: string, filename: string, onError: (m: string) => void) {
  const token = getStoredToken();
  const resp = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    method: url.includes("/export") ? "POST" : "GET",
  });
  if (!resp.ok) {
    onError("Could not download file.");
    return;
  }
  const blob = await resp.blob();
  const href = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(href);
}

// ── /hod/approvals ──
export function HodApprovalsPage() {
  const navigate = useNavigate();
  const [statusTab, setStatusTab] = useState<"submitted" | "returned" | "approved">("submitted");

  const query = useQuery({
    queryKey: ["hod-reports", statusTab],
    queryFn: () =>
      apiRequest<
        Array<{
          id: string;
          subject_code: string;
          subject_name: string;
          teacher_name: string;
          status: string;
          version: number;
          weak_cos_count: number;
          submitted_at: string | null;
        }>
      >(`/hod/reports?status=${statusTab}`),
  });

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Approvals" }]}>
      <PageHeader
        title="Report Approvals"
        description="Review submitted subject OBE reports, approve to update programme PO roll-ups, or return with remarks."
      />

      <div className="mt-5 flex gap-1 border-b border-rule">
        {(["submitted", "returned", "approved"] as const).map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setStatusTab(st)}
            className={`px-4 py-2 text-[13px] font-medium border-b-2 -mb-[1px] capitalize ${
              statusTab === st
                ? "border-navy text-navy"
                : "border-transparent text-ink-soft hover:text-navy"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      <div className="mt-5">
        {query.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading reports…</div>
        ) : !query.data?.length ? (
          <EmptyState
            title={`No ${statusTab} reports`}
            description="Reports submitted by faculty will appear here."
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Code</th>
                  <th>Subject</th>
                  <th>Faculty</th>
                  <th className="w-24">Version</th>
                  <th className="w-24">Weak COs</th>
                  <th className="w-40">Submitted</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => navigate(`/hod/approvals/${r.id}`)}
                    className="cursor-pointer"
                  >
                    <td className="font-mono font-medium text-navy">{r.subject_code}</td>
                    <td className="font-medium">{r.subject_name}</td>
                    <td>{r.teacher_name}</td>
                    <td className="font-mono text-[12px]">v{r.version}</td>
                    <td className="font-mono tabular-nums">{r.weak_cos_count}</td>
                    <td className="text-[12px] text-ink-soft">
                      {formatDateTime(r.submitted_at)}
                    </td>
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

// ── /hod/approvals/:reportId ──
export function HodReportReviewPage() {
  const { reportId } = useParams<{ reportId: string }>();
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const [remarks, setRemarks] = useState("");
  const [busy, setBusy] = useState(false);

  const query = useQuery({
    queryKey: ["hod-report-detail", reportId],
    queryFn: () =>
      apiRequest<{
        subject: { code: string; name: string };
        academic_year: string;
        faculty_name: string;
        report_status: string;
        report_version: number;
        hod_remarks: string | null;
        co_results: Array<{
          co: string;
          final_level: number | null;
          direct_level: number | null;
          indirect_level: number | null;
          is_weak: boolean;
          severity: string | null;
        }>;
        po_results: Array<{ po: string; course_level: number }>;
        pso_results: Array<{ pso: string; course_level: number }>;
        remedial_actions: Array<{ co_code: string; title: string; type: string; status: string }>;
        ai_metrics: { total: number; agreement_rate: number | null };
      }>(`/hod/reports/${reportId}`),
    enabled: Boolean(reportId),
  });

  const act = async (endpoint: "approve" | "return" | "reopen") => {
    if ((endpoint === "return" || endpoint === "reopen") && remarks.trim().length < 3) {
      pushToast("Please provide remarks (minimum 3 characters).", "error");
      return;
    }
    setBusy(true);
    try {
      await apiRequest(`/hod/reports/${reportId}/${endpoint}`, {
        method: "POST",
        body: JSON.stringify({ remarks: remarks.trim() || null }),
      });
      setRemarks("");
      await qc.invalidateQueries({ queryKey: ["hod-report-detail", reportId] });
      await qc.invalidateQueries({ queryKey: ["hod-reports"] });
      await qc.invalidateQueries({ queryKey: ["hod-pos"] });
      pushToast(
        endpoint === "approve"
          ? "Report approved and programme PO roll-up updated."
          : "Report returned to teacher.",
      );
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Action failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const d = query.data;
  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/hod" },
        { label: "Approvals", to: "/hod/approvals" },
        { label: d?.subject.code ?? "Report" },
      ]}
    >
      {!d ? (
        <div className="text-[13px] text-ink-soft">Loading report…</div>
      ) : (
        <div className="space-y-6">
          <PageHeader
            title={`${d.subject.code} · ${d.subject.name}`}
            description={`${d.faculty_name} · Academic Year ${d.academic_year} · Version v${d.report_version}`}
            actions={
              <Button
                variant="secondary"
                onClick={() =>
                  void downloadWithAuth(
                    `/api/v1/hod/reports/${reportId}/download?format=pdf`,
                    `${d.subject.code}_OBE_Report.pdf`,
                    (m) => pushToast(m, "error"),
                  )
                }
              >
                <Download className="w-4 h-4" /> Download PDF
              </Button>
            }
          />

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 space-y-5">
              <div className="border border-rule rounded overflow-x-auto bg-surface">
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th>CO</th>
                      <th>Direct</th>
                      <th>Indirect</th>
                      <th>Final</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.co_results.map((c) => (
                      <tr key={c.co}>
                        <td className="font-mono font-medium text-navy">{c.co}</td>
                        <td className="font-mono">{c.direct_level?.toFixed(2) ?? "—"}</td>
                        <td className="font-mono">{c.indirect_level?.toFixed(2) ?? "—"}</td>
                        <td>
                          <LevelCell value={c.final_level} />
                        </td>
                        <td>
                          <StatusBadge
                            status={c.is_weak ? "expired" : "active"}
                            label={c.is_weak ? `Weak (${c.severity})` : "Met"}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <CoAttainmentBarChart data={d.co_results} />
              <PoRadarChart
                data={[
                  ...d.po_results.map((p) => ({ label: p.po, value: p.course_level })),
                  ...d.pso_results.map((p) => ({ label: p.pso, value: p.course_level })),
                ]}
              />
            </div>

            <aside className="space-y-4">
              <div className="bg-surface border border-rule rounded p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <span className="label-caps">Decision</span>
                  <StatusBadge
                    status={
                      d.report_status === "approved"
                        ? "active"
                        : d.report_status === "returned"
                          ? "expired"
                          : "pending"
                    }
                    label={d.report_status}
                  />
                </div>
                {d.hod_remarks && (
                  <div className="text-[12px] bg-paper border border-rule rounded p-3">
                    <span className="font-medium">Previous remarks:</span> {d.hod_remarks}
                  </div>
                )}
                <Field label="Remarks (required to return or reopen)">
                  <textarea
                    rows={3}
                    className={TEXTAREA_CLS}
                    value={remarks}
                    onChange={(e) => setRemarks(e.target.value)}
                  />
                </Field>
                {d.report_status === "submitted" && (
                  <div className="flex flex-col gap-2">
                    <Button loading={busy} onClick={() => void act("approve")}>
                      Approve &amp; roll up
                    </Button>
                    <Button variant="danger" loading={busy} onClick={() => void act("return")}>
                      Return to teacher
                    </Button>
                  </div>
                )}
                {d.report_status === "approved" && (
                  <Button variant="secondary" loading={busy} onClick={() => void act("reopen")}>
                    Reopen report
                  </Button>
                )}
              </div>

              {d.ai_metrics.total > 0 && (
                <div className="bg-surface border border-rule rounded p-4 text-[12px] space-y-1">
                  <div className="label-caps">AI Oversight Evidence</div>
                  <div>Total suggestions: {d.ai_metrics.total}</div>
                  <div>
                    Agreement rate:{" "}
                    {d.ai_metrics.agreement_rate !== null
                      ? `${(d.ai_metrics.agreement_rate * 100).toFixed(1)}%`
                      : "—"}
                  </div>
                </div>
              )}
            </aside>
          </div>
        </div>
      )}
    </AppShell>
  );
}

// ── /hod/attainment ──
export function HodAttainmentPage() {
  const { pushToast } = useToast();
  const poQuery = useQuery({
    queryKey: ["hod-po-attainment"],
    queryFn: () =>
      apiRequest<{
        programme: { name: string } | null;
        approved_subjects_count: number;
        items: Array<{
          id: string;
          code: string;
          title: string;
          direct_level: number;
          final_level: number;
          subjects_counted: number;
        }>;
      }>("/hod/attainment/pos"),
  });
  const psoQuery = useQuery({
    queryKey: ["hod-pso-attainment"],
    queryFn: () =>
      apiRequest<{
        items: Array<{
          id: string;
          code: string;
          title: string;
          direct_level: number;
          final_level: number;
          subjects_counted: number;
        }>;
      }>("/hod/attainment/psos"),
  });

  const combined = [...(poQuery.data?.items ?? []), ...(psoQuery.data?.items ?? [])];

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Attainment" }]}>
      <PageHeader
        title="Programme PO / PSO Attainment"
        description={
          poQuery.data
            ? `${poQuery.data.programme?.name ?? "Department"} · Based on ${poQuery.data.approved_subjects_count} approved subject report(s).`
            : "Approved subject roll-up across Program Outcomes."
        }
        actions={
          <Button
            variant="secondary"
            onClick={() =>
              void downloadWithAuth(
                "/api/v1/hod/department-report/export?format=xlsx",
                "Department_NBA_Report.xlsx",
                (m) => pushToast(m, "error"),
              )
            }
          >
            <Download className="w-4 h-4" /> Export Excel
          </Button>
        }
      />

      <div className="mt-6 space-y-6">
        {!combined.length ? (
          <EmptyState
            title="No approved reports yet"
            description="Approve at least one subject report under Approvals to compute programme PO/PSO attainment."
            action={
              <Link to="/hod/approvals">
                <Button>Open Approvals</Button>
              </Link>
            }
          />
        ) : (
          <>
            <PoRadarChart
              data={combined.map((r) => ({ label: r.code, value: r.final_level }))}
              caption="Figure 1. Programme-level PO & PSO attainment (approved subjects only)."
            />
            <div className="border border-rule rounded overflow-x-auto bg-surface">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th className="w-24">Code</th>
                    <th>Outcome</th>
                    <th className="w-28">Direct</th>
                    <th className="w-28">Final</th>
                    <th className="w-32">Subjects Counted</th>
                  </tr>
                </thead>
                <tbody>
                  {combined.map((r) => (
                    <tr key={r.id}>
                      <td className="font-mono font-medium text-navy">{r.code}</td>
                      <td>{r.title}</td>
                      <td className="font-mono tabular-nums">{r.direct_level.toFixed(2)}</td>
                      <td>
                        <LevelCell value={r.final_level} />
                      </td>
                      <td className="font-mono tabular-nums">{r.subjects_counted}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

// ── /hod/weak-cos ──
export function HodWeakCosPage() {
  const query = useQuery({
    queryKey: ["hod-weak-cos"],
    queryFn: () =>
      apiRequest<
        Array<{
          flag_id: string;
          subject_id: string;
          subject_code: string;
          co_code: string;
          severity: string;
          gap: number;
          probable_causes: string[];
          status: string;
        }>
      >("/hod/weak-cos"),
  });

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Weak COs" }]}>
      <PageHeader
        title="Department Weak COs"
        description="Weak Course Outcomes across all department subjects, sorted by severity."
      />
      <div className="mt-6">
        {!query.data?.length ? (
          <EmptyState
            title="No weak COs flagged"
            description="Run attainment inside subjects to surface weak COs."
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Subject</th>
                  <th className="w-20">CO</th>
                  <th className="w-28">Severity</th>
                  <th className="w-20">Gap</th>
                  <th>Probable Causes</th>
                  <th className="w-24">Status</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((w) => (
                  <tr key={w.flag_id}>
                    <td className="font-mono text-navy">
                      <Link to={`/hod/subjects/${w.subject_id}`} className="hover:underline">
                        {w.subject_code}
                      </Link>
                    </td>
                    <td className="font-mono font-medium">{w.co_code}</td>
                    <td>
                      <StatusBadge
                        status={w.severity === "critical" ? "expired" : "pending"}
                        label={w.severity}
                      />
                    </td>
                    <td className="font-mono tabular-nums">{w.gap.toFixed(2)}</td>
                    <td className="text-[12px] text-ink-soft">
                      {w.probable_causes.slice(0, 2).join(" ")}
                    </td>
                    <td>
                      <StatusBadge status={w.status === "closed" ? "active" : "draft"} label={w.status} />
                    </td>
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

// ── /hod/improvement ──
export function HodImprovementPage() {
  const query = useQuery({
    queryKey: ["hod-improvement-list"],
    queryFn: () =>
      apiRequest<
        Array<{
          subject_id: string;
          subject_code: string;
          subject_name: string;
          actions_count: number;
          completed_count: number;
        }>
      >("/hod/improvement"),
  });

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Improvement" }]}>
      <PageHeader
        title="Continuous Improvement Tracker"
        description="Track remedial actions and measured before/after outcomes by subject."
      />
      <div className="mt-6">
        {!query.data?.length ? (
          <EmptyState
            title="No remedial actions logged yet"
            description="Teachers record remedial actions after running attainment on weak COs."
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Code</th>
                  <th>Subject</th>
                  <th className="w-28">Actions</th>
                  <th className="w-28">Completed</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((r) => (
                  <tr key={r.subject_id}>
                    <td className="font-mono text-navy">
                      <Link to={`/hod/improvement/${r.subject_id}`} className="hover:underline">
                        {r.subject_code}
                      </Link>
                    </td>
                    <td className="font-medium">{r.subject_name}</td>
                    <td className="font-mono tabular-nums">{r.actions_count}</td>
                    <td className="font-mono tabular-nums">{r.completed_count}</td>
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

export function HodImprovementDetailPage() {
  const { subjectId } = useParams<{ subjectId: string }>();
  const query = useQuery({
    queryKey: ["hod-improvement-detail", subjectId],
    queryFn: () =>
      apiRequest<{
        subject: { code: string; name: string };
        actions: Array<{
          id: string;
          co_code: string;
          title: string;
          type: string;
          status: string;
          outcomes: Array<{ pre_level: number; post_level: number; measured_on: string }>;
        }>;
      }>(`/hod/improvement/${subjectId}`),
    enabled: Boolean(subjectId),
  });

  const d = query.data;
  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/hod" },
        { label: "Improvement", to: "/hod/improvement" },
        { label: d?.subject.code ?? "Detail" },
      ]}
    >
      <PageHeader
        title={d ? `${d.subject.code} · ${d.subject.name}` : "Improvement Detail"}
        description="Remedial actions and measured pre/post attainment levels."
      />
      <div className="mt-6 border border-rule rounded overflow-x-auto bg-surface">
        <table className="ledger-table">
          <thead>
            <tr>
              <th>CO</th>
              <th>Action</th>
              <th>Status</th>
              <th>Pre → Post Level</th>
            </tr>
          </thead>
          <tbody>
            {(d?.actions ?? []).map((a) => (
              <tr key={a.id}>
                <td className="font-mono font-medium text-navy">{a.co_code}</td>
                <td>{a.title}</td>
                <td>
                  <StatusBadge status={a.status === "completed" ? "active" : "draft"} label={a.status} />
                </td>
                <td className="font-mono text-[12px]">
                  {a.outcomes.length
                    ? a.outcomes.map((o) => `${o.pre_level.toFixed(2)} → ${o.post_level.toFixed(2)}`).join(", ")
                    : "Pending measurement"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </AppShell>
  );
}

// ── /hod/reports ──
export function HodReportsPage() {
  const { pushToast } = useToast();
  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/hod" }, { label: "Reports" }]}>
      <PageHeader
        title="Department NBA Reports"
        description="Export approved-only department attainment summaries in PDF or Excel format."
      />
      <div className="mt-6 bg-surface border border-rule rounded p-6 flex flex-wrap gap-3">
        <Button
          onClick={() =>
            void downloadWithAuth(
              "/api/v1/hod/department-report/export?format=pdf",
              "Department_NBA_Report.pdf",
              (m) => pushToast(m, "error"),
            )
          }
        >
          <Download className="w-4 h-4" /> Export Department PDF
        </Button>
        <Button
          variant="secondary"
          onClick={() =>
            void downloadWithAuth(
              "/api/v1/hod/department-report/export?format=xlsx",
              "Department_NBA_Report.xlsx",
              (m) => pushToast(m, "error"),
            )
          }
        >
          <Download className="w-4 h-4" /> Export Department Excel
        </Button>
      </div>
    </AppShell>
  );
}

