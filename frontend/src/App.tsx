import { Navigate, Route, Routes } from "react-router-dom";

import { roleHomePath, useAuth } from "./auth/AuthProvider";
import { RequireRole } from "./auth/RequireRole";
import {
  AdminAuditPage,
  AdminDashboardPage,
  AdminDepartmentDetailPage,
  AdminDepartmentsPage,
  AdminInstitutionPage,
  AdminInvitesPage,
} from "./features/admin/AdminPages";
import { AdminDeptAttainmentPage, AdminNbaRollupPage } from "./features/admin/AdminRollupPages";
import {
  HodApprovalsPage,
  HodAttainmentPage,
  HodImprovementDetailPage,
  HodImprovementPage,
  HodReportReviewPage,
  HodReportsPage,
  HodWeakCosPage,
} from "./features/hod/HodMonitoringPages";
import {
  HodAssignmentsPage,
  HodAuditPage,
  HodSubjectCreatePage,
  HodSubjectDetailPage,
  HodSubjectsPage,
  HodTeacherDetailPage,
  HodTeachersPage,
} from "./features/hod/HodAcademicPages";
import { HodDashboardPage, HodSetupPage } from "./features/hod/HodSetupPages";
import { AcceptInvitePage } from "./pages/AcceptInvitePage";
import { AssumptionsPage } from "./pages/AssumptionsPage";
import { DesignSystemPage } from "./pages/DesignSystemPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SetupPage } from "./pages/SetupPage";
import {
  WorkspaceAttainmentTab,
  WorkspaceCoverageTab,
  WorkspaceRemedialTab,
  WorkspaceReportTab,
  WorkspaceReviewTab,
} from "./features/teacher/TeacherAnalyticsTabs";
import {
  WorkspaceAssessmentDetailTab,
  WorkspaceAssessmentsTab,
} from "./features/teacher/TeacherAssessTabs";
import {
  WorkspaceMappingTab,
  WorkspaceMaterialsTab,
  WorkspaceOutcomesTab,
  WorkspaceOverviewTab,
  WorkspaceStudentsTab,
} from "./features/teacher/TeacherSetupTabs";
import {
  TeacherReviewQueuePage,
  TeacherSubjectsPage,
  TeacherValidationLogPage,
  TeacherWorkspaceLayout,
} from "./features/teacher/TeacherWorkspaceShell";
import { TeacherAuditPage } from "./pages/TeacherPages";

function HomeRedirect() {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper text-ink-soft text-[13px]">
        Loading…
      </div>
    );
  }
  return <Navigate to={user ? roleHomePath(user.role) : "/login"} replace />;
}

export function App() {
  return (
    <Routes>
      {/* Root & Public */}
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/setup" element={<SetupPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/invite/:token" element={<AcceptInvitePage />} />
      <Route path="/assumptions" element={<AssumptionsPage />} />
      <Route path="/design-register" element={<DesignSystemPage />} />

      {/* Shared authenticated */}
      <Route
        path="/profile"
        element={
          <RequireRole>
            <ProfilePage />
          </RequireRole>
        }
      />

      {/* Super Admin */}
      <Route
        path="/admin"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminDashboardPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/institution"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminInstitutionPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/departments"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminDepartmentsPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/departments/:id"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminDepartmentDetailPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/departments/:id/attainment"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminDeptAttainmentPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/nba-rollup"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminNbaRollupPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/invites"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminInvitesPage />
          </RequireRole>
        }
      />
      <Route
        path="/admin/audit"
        element={
          <RequireRole roles={["super_admin"]}>
            <AdminAuditPage />
          </RequireRole>
        }
      />

      {/* HoD */}
      <Route
        path="/hod"
        element={
          <RequireRole roles={["hod"]}>
            <HodDashboardPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/setup"
        element={
          <RequireRole roles={["hod"]}>
            <HodSetupPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/teachers"
        element={
          <RequireRole roles={["hod"]}>
            <HodTeachersPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/teachers/:id"
        element={
          <RequireRole roles={["hod"]}>
            <HodTeacherDetailPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/subjects"
        element={
          <RequireRole roles={["hod"]}>
            <HodSubjectsPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/subjects/new"
        element={
          <RequireRole roles={["hod"]}>
            <HodSubjectCreatePage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/subjects/:id"
        element={
          <RequireRole roles={["hod"]}>
            <HodSubjectDetailPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/assignments"
        element={
          <RequireRole roles={["hod"]}>
            <HodAssignmentsPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/approvals"
        element={
          <RequireRole roles={["hod"]}>
            <HodApprovalsPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/approvals/:reportId"
        element={
          <RequireRole roles={["hod"]}>
            <HodReportReviewPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/attainment"
        element={
          <RequireRole roles={["hod"]}>
            <HodAttainmentPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/weak-cos"
        element={
          <RequireRole roles={["hod"]}>
            <HodWeakCosPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/improvement"
        element={
          <RequireRole roles={["hod"]}>
            <HodImprovementPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/improvement/:subjectId"
        element={
          <RequireRole roles={["hod"]}>
            <HodImprovementDetailPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/reports"
        element={
          <RequireRole roles={["hod"]}>
            <HodReportsPage />
          </RequireRole>
        }
      />
      <Route
        path="/hod/audit"
        element={
          <RequireRole roles={["hod"]}>
            <HodAuditPage />
          </RequireRole>
        }
      />

      {/* Teacher */}
      <Route
        path="/teacher"
        element={
          <RequireRole roles={["teacher"]}>
            <TeacherSubjectsPage />
          </RequireRole>
        }
      />
      <Route
        path="/teacher/review"
        element={
          <RequireRole roles={["teacher"]}>
            <TeacherReviewQueuePage />
          </RequireRole>
        }
      />
      <Route
        path="/teacher/validation"
        element={
          <RequireRole roles={["teacher"]}>
            <TeacherValidationLogPage />
          </RequireRole>
        }
      />
      <Route
        path="/teacher/subjects/:subjectId"
        element={
          <RequireRole roles={["teacher"]}>
            <TeacherWorkspaceLayout />
          </RequireRole>
        }
      >
        <Route index element={<Navigate to="overview" replace />} />
        <Route path="overview" element={<WorkspaceOverviewTab />} />
        <Route path="outcomes" element={<WorkspaceOutcomesTab />} />
        <Route path="mapping" element={<WorkspaceMappingTab />} />
        <Route path="materials" element={<WorkspaceMaterialsTab />} />
        <Route path="assessments" element={<WorkspaceAssessmentsTab />} />
        <Route path="assessments/:assessmentId" element={<WorkspaceAssessmentDetailTab />} />
        <Route path="students" element={<WorkspaceStudentsTab />} />
        <Route path="review" element={<WorkspaceReviewTab />} />
        <Route path="coverage" element={<WorkspaceCoverageTab />} />
        <Route path="attainment" element={<WorkspaceAttainmentTab />} />
        <Route path="remedial" element={<WorkspaceRemedialTab />} />
        <Route path="report" element={<WorkspaceReportTab />} />
      </Route>
      <Route
        path="/teacher/audit"
        element={
          <RequireRole roles={["teacher"]}>
            <TeacherAuditPage />
          </RequireRole>
        }
      />

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
