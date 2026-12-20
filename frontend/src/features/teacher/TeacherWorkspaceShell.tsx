import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, NavLink, Outlet, useParams } from "react-router-dom";

import { apiRequest, ApiError } from "../../api/client";
import { AppShell } from "../../components/layout/AppShell";
import { AiStatusBadge, ConfidenceChip, SourceBadge } from "../../components/ui/AcademicWidgets";
import {
  Button,
  EmptyState,
  formatDateTime,
  PageHeader,
  StatusBadge,
  useToast,
} from "../../components/ui/primitives";

interface TeacherSubjectCard {
  id: string;
  code: string;
  name: string;
  semester: number;
  credits: number;
}

interface ReviewQueueItem {
  id: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  kind: string;
  confidence: number;
  rationale: string;
  source: string;
}

interface CrossValidationError {
  id: string;
  subject_id: string | null;
  subject_code: string;
  row_ref: string;
  field: string | null;
  error_code: string;
  message: string;
  severity: "error" | "warning";
  resolved: boolean;
  created_at: string;
}

export function TeacherSubjectsPage() {
  const query = useQuery({
    queryKey: ["teacher-subjects"],
    queryFn: () => apiRequest<TeacherSubjectCard[]>("/teacher/subjects"),
  });

  return (
    <AppShell breadcrumbs={[{ label: "My Subjects" }]}>
      <PageHeader
        title="My subjects"
        description="Select an assigned subject to manage outcomes, mappings, marks, AI review, attainment, and report submission."
      />

      <div className="mt-6">
        {query.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading assigned subjects…</div>
        ) : !query.data?.length ? (
          <EmptyState
            title="No subjects assigned yet"
            description="Your Head of Department will assign subjects to you."
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {query.data.map((s) => (
              <Link
                key={s.id}
                to={`/teacher/subjects/${s.id}/overview`}
                className="bg-surface border border-rule hover:border-maroon rounded p-5 flex flex-col justify-between transition-colors"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[12px] font-medium text-maroon">{s.code}</span>
                    <span className="font-mono text-[11px] text-ink-faint">
                      Sem {s.semester} · {s.credits} cr
                    </span>
                  </div>
                  <h2 className="font-serif text-[18px] font-semibold text-navy mt-1.5 leading-snug">
                    {s.name}
                  </h2>
                </div>
                <div className="mt-4 pt-3 border-t border-rule text-[12px] font-medium text-navy">
                  Open workspace →
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}

export function TeacherReviewQueuePage() {
  const query = useQuery({
    queryKey: ["teacher-review-queue"],
    queryFn: () => apiRequest<ReviewQueueItem[]>("/teacher/review-queue"),
  });

  return (
    <AppShell breadcrumbs={[{ label: "My Subjects", to: "/teacher" }, { label: "Review Queue" }]}>
      <PageHeader
        title="AI Review Queue"
        description="Pending AI suggestions awaiting your explicit faculty approval."
      />
      <div className="mt-6">
        {query.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading review queue…</div>
        ) : !query.data?.length ? (
          <EmptyState
            title="No pending AI suggestions"
            description="Open a subject workspace to run CO quality, mapping, or question-mapping analysis."
            action={
              <Link to="/teacher">
                <Button>Open My Subjects</Button>
              </Link>
            }
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Subject</th>
                  <th className="w-36">Kind</th>
                  <th>Summary</th>
                  <th className="w-32">Confidence</th>
                  <th className="w-40">Source</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((item) => (
                  <tr key={item.id}>
                    <td className="font-mono font-medium text-navy">
                      <Link
                        to={`/teacher/subjects/${item.subject_id}/review`}
                        className="hover:underline"
                      >
                        {item.subject_code}
                      </Link>
                    </td>
                    <td className="font-mono text-[12px]">{item.kind}</td>
                    <td className="text-[12px] text-ink-soft">{item.rationale}</td>
                    <td>
                      <ConfidenceChip confidence={item.confidence} />
                    </td>
                    <td>
                      <SourceBadge source={item.source} />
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

export function TeacherValidationLogPage() {
  const qc = useQueryClient();
  const { pushToast } = useToast();
  const query = useQuery({
    queryKey: ["teacher-validation-log"],
    queryFn: () => apiRequest<CrossValidationError[]>("/teacher/validation-errors"),
  });

  const resolve = async (id: string) => {
    try {
      await apiRequest(`/teacher/validation-errors/${id}`, { method: "PATCH" });
      await qc.invalidateQueries({ queryKey: ["teacher-validation-log"] });
      pushToast("Marked resolved.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not resolve issue.", "error");
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: "My Subjects", to: "/teacher" }, { label: "Validation Log" }]}>
      <PageHeader
        title="Validation Error Log"
        description="Upload parsing errors, warnings, and rejected AI items across your subjects."
      />
      <div className="mt-6">
        {query.isLoading ? (
          <div className="text-[13px] text-ink-soft">Loading validation log…</div>
        ) : !query.data?.length ? (
          <EmptyState
            title="Validation log is clean"
            description="No parsing errors or warnings have been recorded."
          />
        ) : (
          <div className="border border-rule rounded overflow-x-auto bg-surface">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-24">Subject</th>
                  <th className="w-24">Row</th>
                  <th className="w-40">Code</th>
                  <th>Message</th>
                  <th className="w-24">Severity</th>
                  <th className="w-32">Action</th>
                </tr>
              </thead>
              <tbody>
                {query.data.map((e) => (
                  <tr key={e.id}>
                    <td className="font-mono text-navy">{e.subject_code}</td>
                    <td className="font-mono text-[12px]">{e.row_ref}</td>
                    <td className="font-mono text-[11px]">{e.error_code}</td>
                    <td className="text-[12px]">
                      <div>{e.message}</div>
                      <div className="text-[10px] text-ink-faint mt-0.5">
                        {formatDateTime(e.created_at)}
                      </div>
                    </td>
                    <td>
                      <StatusBadge
                        status={e.severity === "error" ? "expired" : "pending"}
                        label={e.severity}
                      />
                    </td>
                    <td>
                      {e.resolved ? (
                        <StatusBadge status="active" label="Resolved" />
                      ) : (
                        <Button size="sm" variant="secondary" onClick={() => void resolve(e.id)}>
                          Mark resolved
                        </Button>
                      )}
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

const WORKSPACE_TABS = [
  { key: "overview", label: "Overview" },
  { key: "outcomes", label: "Outcomes" },
  { key: "mapping", label: "Mapping" },
  { key: "materials", label: "Materials" },
  { key: "assessments", label: "Assessments" },
  { key: "students", label: "Students" },
  { key: "review", label: "AI Review" },
  { key: "coverage", label: "Coverage & Gaps" },
  { key: "attainment", label: "Attainment" },
  { key: "remedial", label: "Remedial" },
  { key: "report", label: "Report" },
];

export function TeacherWorkspaceLayout() {
  const { subjectId } = useParams<{ subjectId: string }>();

  const wsQuery = useQuery({
    queryKey: ["teacher-workspace", subjectId],
    queryFn: () =>
      apiRequest<{
        subject: { id: string; code: string; name: string; semester: number; credits: number };
        counts: {
          course_outcomes: number;
          students_enrolled: number;
          assessments: number;
          teaching_materials: number;
        };
      }>(`/teacher/subjects/${subjectId}/workspace`),
    enabled: Boolean(subjectId),
  });

  const aiStatusQuery = useQuery({
    queryKey: ["teacher-ai-status", subjectId],
    queryFn: () =>
      apiRequest<{ mode: string; live_available: boolean; last_source: string }>(
        `/teacher/subjects/${subjectId}/ai/status`,
      ),
    enabled: Boolean(subjectId),
    staleTime: 0,
    refetchInterval: 30_000,
    refetchOnWindowFocus: true,
  });

  const subj = wsQuery.data?.subject;

  return (
    <AppShell
      breadcrumbs={[
        { label: "My Subjects", to: "/teacher" },
        { label: subj ? `${subj.code} · ${subj.name}` : "Workspace" },
      ]}
    >
      {wsQuery.isError ? (
        <EmptyState
          title="Subject not found"
          description="You do not have access to this subject or it does not exist."
          action={
            <Link to="/teacher">
              <Button>Back to My Subjects</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-rule">
            <div>
              <div className="font-mono text-[12px] text-maroon font-medium">
                {subj?.code ?? "…"} · Semester {subj?.semester ?? "—"} · {subj?.credits ?? "—"}{" "}
                credits
              </div>
              <h1 className="font-serif text-[26px] font-semibold text-navy mt-0.5">
                {subj?.name ?? "Loading subject…"}
              </h1>
            </div>
            <div className="flex items-center gap-2">
              {aiStatusQuery.data && (
                <AiStatusBadge liveAvailable={aiStatusQuery.data.live_available} />
              )}
            </div>
          </div>

          <nav
            className="flex flex-wrap gap-0.5 border-b border-rule"
            aria-label="Subject workspace tabs"
          >
            {WORKSPACE_TABS.map((t) => (
              <NavLink
                key={t.key}
                to={`/teacher/subjects/${subjectId}/${t.key}`}
                className={({ isActive }) =>
                  [
                    "px-3 py-2 text-[12px] font-medium border-b-2 whitespace-nowrap transition-colors",
                    isActive
                      ? "border-maroon text-navy bg-surface"
                      : "border-transparent text-ink-soft hover:text-navy",
                  ].join(" ")
                }
              >
                {t.label}
              </NavLink>
            ))}
          </nav>

          <Outlet />
        </div>
      )}
    </AppShell>
  );
}

