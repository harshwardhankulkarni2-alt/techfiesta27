import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import { apiRequest, getStoredToken } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { LevelCell, PoRadarChart } from "../../components/ui/AcademicWidgets";
import { Button, EmptyState, PageHeader, useToast } from "../../components/ui/primitives";

async function downloadExport(format: "pdf" | "xlsx", onError: (m: string) => void) {
  const token = getStoredToken();
  const resp = await fetch(`/api/v1/admin/nba-rollup/export?format=${format}`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!resp.ok) {
    onError("Export failed.");
    return;
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `POORNA_NBA_Rollup.${format}`;
  a.click();
  URL.revokeObjectURL(url);
}

// ── /admin/nba-rollup ──
export function AdminNbaRollupPage() {
  const { pushToast } = useToast();
  const query = useQuery({
    queryKey: ["admin-nba-rollup"],
    queryFn: () =>
      apiRequest<{
        academic_year: string;
        approved_total: number;
        subjects_total: number;
        institution_mean_po: number | null;
        institution_po: Record<string, number>;
        departments: Array<{
          department_id: string;
          department_code: string;
          department_name: string;
          approved_subjects: number;
          total_subjects: number;
          mean_po: number | null;
          has_approved_reports: boolean;
        }>;
      }>("/admin/nba-rollup"),
  });

  const d = query.data;
  const radarData = Object.entries(d?.institution_po ?? {}).map(([label, value]) => ({
    label,
    value,
  }));

  return (
    <AppShell breadcrumbs={[{ label: "Overview", to: "/admin" }, { label: "NBA Roll-up" }]}>
      <PageHeader
        title="Institution NBA Roll-up"
        description={
          d
            ? `Academic Year ${d.academic_year} · Approved reports: ${d.approved_total} of ${d.subjects_total} subjects`
            : "Approved-only roll-up across all departments."
        }
        actions={
          <div className="flex gap-2">
            <Button
              onClick={() => void downloadExport("pdf", (m) => pushToast(m, "error"))}
            >
              <Download className="w-4 h-4" /> Export PDF
            </Button>
            <Button
              variant="secondary"
              onClick={() => void downloadExport("xlsx", (m) => pushToast(m, "error"))}
            >
              <Download className="w-4 h-4" /> Export Excel
            </Button>
          </div>
        }
      />

      {!d ? (
        <div className="mt-6 text-[13px] text-ink-soft">Loading roll-up…</div>
      ) : (
        <div className="mt-6 space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-surface border border-rule rounded p-4">
              <div className="label-caps">Approved Coverage</div>
              <div className="font-serif text-[26px] font-semibold text-navy tabular-nums mt-1">
                {d.approved_total} / {d.subjects_total}
              </div>
            </div>
            <div className="bg-surface border border-rule rounded p-4">
              <div className="label-caps">Institution Mean PO</div>
              <div className="font-serif text-[26px] font-semibold text-navy tabular-nums mt-1">
                {d.institution_mean_po !== null ? d.institution_mean_po.toFixed(2) : "—"}
              </div>
            </div>
            <div className="bg-surface border border-rule rounded p-4">
              <div className="label-caps">Departments Counted</div>
              <div className="font-serif text-[26px] font-semibold text-navy tabular-nums mt-1">
                {d.departments.filter((x) => x.has_approved_reports).length} /{" "}
                {d.departments.length}
              </div>
            </div>
          </div>

          {radarData.length > 0 && (
            <PoRadarChart
              data={radarData}
              caption="Figure 1. Institution-wide PO attainment (approved subject reports only)."
            />
          )}

          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Code</th>
                  <th>Department</th>
                  <th className="w-36">Approved Subjects</th>
                  <th className="w-40">Mean PO Level</th>
                </tr>
              </thead>
              <tbody>
                {d.departments.map((dept) => (
                  <tr key={dept.department_id}>
                    <td className="font-mono font-medium text-navy">{dept.department_code}</td>
                    <td>
                      <Link
                        to={`/admin/departments/${dept.department_id}/attainment`}
                        className="font-medium text-navy hover:underline"
                      >
                        {dept.department_name}
                      </Link>
                    </td>
                    <td className="font-mono tabular-nums">
                      {dept.approved_subjects} / {dept.total_subjects}
                    </td>
                    <td>
                      {dept.has_approved_reports ? (
                        <LevelCell value={dept.mean_po} />
                      ) : (
                        <span className="text-[12px] text-ink-faint">No approved reports</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AppShell>
  );
}

// ── /admin/departments/:id/attainment ──
export function AdminDeptAttainmentPage() {
  const { id } = useParams<{ id: string }>();
  const query = useQuery({
    queryKey: ["admin-dept-attainment", id],
    queryFn: () =>
      apiRequest<{
        department_name: string;
        department_code: string;
        academic_year: string;
        approved_subjects: number;
        total_subjects: number;
        mean_po: number | null;
        po_attainment: Record<string, number>;
        pso_attainment: Record<string, number>;
        has_approved_reports: boolean;
      }>(`/admin/departments/${id}/attainment`),
    enabled: Boolean(id),
  });

  const d = query.data;
  const rows = [
    ...Object.entries(d?.po_attainment ?? {}),
    ...Object.entries(d?.pso_attainment ?? {}),
  ];

  return (
    <AppShell
      breadcrumbs={[
        { label: "Overview", to: "/admin" },
        { label: "Departments", to: "/admin/departments" },
        { label: d?.department_code ?? "Dept", to: `/admin/departments/${id}` },
        { label: "Attainment" },
      ]}
    >
      <PageHeader
        title={d ? `${d.department_name} (${d.department_code}) Attainment` : "Department Attainment"}
        description={
          d
            ? `Read-only approved summary · Academic Year ${d.academic_year} · ${d.approved_subjects}/${d.total_subjects} subjects approved`
            : ""
        }
      />

      <div className="mt-6">
        {!d?.has_approved_reports ? (
          <EmptyState
            title="No approved reports"
            description="Only HoD-approved subject reports appear in the institution view."
          />
        ) : (
          <div className="space-y-6">
            <PoRadarChart data={rows.map(([label, value]) => ({ label, value }))} />
            <div className="border border-rule rounded overflow-x-auto bg-surface">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th className="w-28">Outcome</th>
                    <th>Final Level (0–3)</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(([code, val]) => (
                    <tr key={code}>
                      <td className="font-mono font-medium text-navy">{code}</td>
                      <td>
                        <LevelCell value={val} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

