import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import { EmptyState, formatDateTime, PageHeader } from "../components/ui/primitives";

interface TeacherSubject {
  id: string;
  code: string;
  name: string;
  semester: number;
  credits: number;
}

interface TeacherAudit {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  created_at: string;
}

export function TeacherHomePage() {
  const subjectsQuery = useQuery({
    queryKey: ["teacher-subjects"],
    queryFn: () => apiRequest<TeacherSubject[]>("/teacher/subjects"),
  });

  return (
    <AppShell breadcrumbs={[{ label: "My Subjects" }]}>
      <PageHeader
        title="My subjects"
        description="Subjects currently assigned to you for outcome tracking and reporting."
      />

      <div className="mt-6">
        {subjectsQuery.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading assigned subjects…</div>
        ) : subjectsQuery.isError ? (
          <div className="text-[13px] text-bad">Could not load subjects.</div>
        ) : !subjectsQuery.data?.length ? (
          <EmptyState
            title="No subjects assigned yet"
            description="Your Head of Department will assign subjects to you."
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-28">Code</th>
                  <th>Subject</th>
                  <th className="w-28">Semester</th>
                  <th className="w-24">Credits</th>
                </tr>
              </thead>
              <tbody>
                {subjectsQuery.data.map((s) => (
                  <tr key={s.id}>
                    <td className="font-mono font-medium text-navy">{s.code}</td>
                    <td className="font-medium">{s.name}</td>
                    <td className="font-mono tabular-nums">Sem {s.semester}</td>
                    <td className="font-mono tabular-nums">{s.credits}</td>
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

export function TeacherAuditPage() {
  const auditQuery = useQuery({
    queryKey: ["teacher-audit"],
    queryFn: () => apiRequest<TeacherAudit[]>("/teacher/audit-logs"),
  });

  return (
    <AppShell breadcrumbs={[{ label: "My Subjects", to: "/teacher" }, { label: "Audit Log" }]}>
      <PageHeader title="Audit Log" description="Your recorded actions." />
      <div className="mt-6 border border-rule rounded overflow-x-auto bg-surface">
        {auditQuery.isLoading ? (
          <div className="p-5 text-[13px] text-ink-soft">Loading audit log…</div>
        ) : !auditQuery.data?.length ? (
          <div className="p-6 text-[13px] text-ink-soft">No audit entries recorded yet.</div>
        ) : (
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Action</th>
                <th>Entity</th>
              </tr>
            </thead>
            <tbody>
              {auditQuery.data.map((row) => (
                <tr key={row.id}>
                  <td className="font-mono text-[12px] text-ink-soft tabular-nums">
                    {formatDateTime(row.created_at)}
                  </td>
                  <td className="font-mono text-[12px] font-medium text-navy">{row.action}</td>
                  <td className="text-[12px] text-ink-soft">{row.entity_type}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </AppShell>
  );
}

