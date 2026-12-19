export type UserRole = "super_admin" | "hod" | "teacher";
export type InviteStatus = "pending" | "accepted" | "expired" | "revoked";

export interface User {
  id: string;
  institution_id: string;
  department_id: string | null;
  full_name: string;
  email: string;
  role: UserRole;
  designation: string | null;
  employee_id: string | null;
  is_active: boolean;
  last_login_at: string | null;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    details?: Array<{ loc?: string; msg?: string; type?: string }>;
  };
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const TOKEN_KEY = "poorna_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    data = await response.json();
  }

  if (!response.ok) {
    const errBody = data as ApiErrorBody | null;
    const message =
      errBody?.error?.message ?? `Request failed with status ${response.status}`;
    const code = errBody?.error?.code ?? `HTTP_${response.status}`;
    if (response.status === 401 && path !== "/auth/login") {
      setStoredToken(null);
    }
    throw new ApiError(response.status, code, message);
  }

  return data as T;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  ai_mode: string;
  database: string;
  timestamp: string;
}

export const fetchHealth = () => apiRequest<HealthResponse>("/health");

export interface Institution {
  id: string;
  name: string;
  short_name: string;
  city: string;
  state: string;
  affiliating_university: string;
  established_year: number | null;
  current_academic_year_id: string | null;
}

export interface AcademicYear {
  id: string;
  label: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
}

export interface DepartmentSummary {
  id: string;
  name: string;
  code: string;
  established_year: number | null;
  hod_user_id: string | null;
  hod_name: string | null;
  hod_email: string | null;
  hod_status: "active" | "invite_pending" | "invite_expired" | "not_invited";
  pending_invite_id: string | null;
  pending_invite_email: string | null;
  pending_invite_expires_at: string | null;
  teachers_count: number;
  subjects_count: number;
  programmes_count: number;
}

export interface InviteResponse {
  id: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  department_id: string;
  status: InviteStatus;
  expires_at: string;
  invite_link: string | null;
  email_sent: boolean;
  email_note: string | null;
}

export interface AdminInviteListItem {
  id: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  department_id: string;
  department_name: string;
  department_code: string;
  status: InviteStatus;
  expires_at: string;
  invited_by_name: string;
}

export interface ActionItem {
  label: string;
  severity: "info" | "warn" | "bad";
  to: string;
}

export interface AuditLogItem {
  id: string;
  actor_user_id: string | null;
  actor_name: string | null;
  actor_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  ip: string | null;
  created_at: string;
}

export interface Programme {
  id: string;
  department_id: string;
  name: string;
  level: "UG" | "PG";
  duration_years: number;
  intake: number | null;
  po_count: number;
  pso_count: number;
}

export interface ProgramOutcome {
  id: string;
  programme_id: string;
  code: string;
  title: string;
  description: string;
  sort_order: number;
}

export interface ProgramSpecificOutcome {
  id: string;
  programme_id: string;
  code: string;
  title: string;
  description: string;
}

export interface AttainmentSettings {
  department_id: string;
  target_marks_pct: string | number;
  level3_min_pct: string | number;
  level2_min_pct: string | number;
  level1_min_pct: string | number;
  direct_weight: string | number;
  indirect_weight: string | number;
  co_target_level: string | number;
  po_target_level: string | number;
  default_internal_weight: string | number;
  default_end_sem_weight: string | number;
  rollup_weighting: "credits" | "equal";
}

export interface TeacherListItem {
  id: string | null;
  invite_id: string | null;
  full_name: string | null;
  email: string;
  designation: string | null;
  employee_id: string | null;
  status: string;
  assigned_subjects_count: number;
  expires_at: string | null;
}

export interface AssignmentItem {
  id: string;
  subject_id: string;
  subject_code: string;
  subject_name: string;
  semester: number;
  teacher_user_id: string;
  teacher_name: string;
  teacher_email: string;
  academic_year_id: string;
  academic_year_label: string;
  division: string;
  assigned_at: string;
}

export interface CourseOutcomeSummary {
  id: string;
  code: string;
  statement: string;
  bloom_level: number;
  bloom_verb: string;
  status: "draft" | "verified";
  version: number;
}

export interface SubjectItem {
  id: string;
  department_id: string;
  programme_id: string;
  programme_name: string;
  code: string;
  name: string;
  semester: number;
  year_of_study: number;
  credits: string | number;
  theory_practical: "theory" | "practical" | "both";
  syllabus_summary: string | null;
  is_active: boolean;
  assigned_teacher_name: string | null;
  assigned_teacher_id: string | null;
  assignments_count: number;
  co_count: number;
}

export interface SubjectDetail extends SubjectItem {
  assignments: AssignmentItem[];
  course_outcomes: CourseOutcomeSummary[];
}

export interface BloomLevel {
  level: number;
  name: string;
  verbs: string[];
}
