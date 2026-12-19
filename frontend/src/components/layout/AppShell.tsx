import { useQuery } from "@tanstack/react-query";
import {
  BookOpen,
  Building2,
  ClipboardList,
  GitBranch,
  History,
  LayoutDashboard,
  LogOut,
  Mail,
  Settings,
  UserCircle,
  Users,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";

import { apiRequest, type AcademicYear, type UserRole } from "../../api/client";
import { roleHomePath, roleLabel, useAuth } from "../../auth/AuthProvider";

interface BreadcrumbItem {
  label: string;
  to?: string;
}

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  end?: boolean;
}

const ADMIN_NAV: NavItem[] = [
  { to: "/admin", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/admin/institution", label: "Institution", icon: Building2 },
  { to: "/admin/departments", label: "Departments", icon: ClipboardList },
  { to: "/admin/invites", label: "Invitations", icon: Mail },
  { to: "/admin/nba-rollup", label: "NBA Roll-up", icon: BookOpen },
  { to: "/admin/audit", label: "Audit Log", icon: History },
];

const HOD_NAV: NavItem[] = [
  { to: "/hod", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/hod/setup", label: "Department Setup", icon: Settings },
  { to: "/hod/teachers", label: "Teachers", icon: Users },
  { to: "/hod/subjects", label: "Subjects", icon: BookOpen },
  { to: "/hod/assignments", label: "Assignments", icon: GitBranch },
  { to: "/hod/approvals", label: "Approvals", icon: ClipboardList },
  { to: "/hod/attainment", label: "Attainment", icon: LayoutDashboard },
  { to: "/hod/weak-cos", label: "Weak COs", icon: Mail },
  { to: "/hod/improvement", label: "Improvement", icon: GitBranch },
  { to: "/hod/reports", label: "Reports", icon: BookOpen },
  { to: "/hod/audit", label: "Audit Log", icon: History },
];

const TEACHER_NAV: NavItem[] = [
  { to: "/teacher", label: "My Subjects", icon: BookOpen, end: true },
  { to: "/teacher/review", label: "Review Queue", icon: ClipboardList },
  { to: "/teacher/validation", label: "Validation Log", icon: Settings },
  { to: "/teacher/audit", label: "Audit Log", icon: History },
];

function navForRole(role: UserRole): NavItem[] {
  if (role === "super_admin") return ADMIN_NAV;
  if (role === "hod") return HOD_NAV;
  return TEACHER_NAV;
}

function accentBarClass(role: UserRole): string {
  if (role === "hod") return "bg-[#1F5F5B]";
  if (role === "teacher") return "bg-maroon";
  return "bg-navy";
}

function roleBadgeClass(role: UserRole): string {
  if (role === "hod") return "border-[#3c8d87]/60 text-[#bfe5e2]";
  if (role === "teacher") return "border-[#b84b59]/60 text-[#f3ccd1]";
  return "border-white/25 text-white/85";
}

export function AppShell({
  breadcrumbs,
  children,
}: {
  breadcrumbs: BreadcrumbItem[];
  children: ReactNode;
}) {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);

  const yearsQuery = useQuery({
    queryKey: ["shared-academic-years"],
    queryFn: () => apiRequest<AcademicYear[]>("/shared/academic-years"),
    enabled: Boolean(user),
    staleTime: 60_000,
  });

  const currentYear = yearsQuery.data?.find((y) => y.is_current)?.label ?? "—";
  const accessDenied = (location.state as { accessDenied?: string } | null)?.accessDenied;

  const handleSignOut = async () => {
    await signOut();
    navigate("/login", { replace: true });
  };

  if (!user) return null;
  const items = navForRole(user.role);

  return (
    <div className="min-h-screen flex bg-paper text-ink">
      <aside className="w-[248px] shrink-0 bg-navy text-paper flex flex-col border-r border-navy-soft">
        <div className="px-5 py-5 border-b border-white/10">
          <Link to={roleHomePath(user.role)} className="flex items-center gap-3">
            <div
              className="w-9 h-9 rounded-full bg-maroon text-paper flex items-center justify-center font-serif font-bold text-xs tracking-wider border border-white/20"
              aria-hidden="true"
            >
              PICT
            </div>
            <div className="min-w-0">
              <div className="font-serif text-base font-semibold leading-tight tracking-tight text-white">
                POORNA
              </div>
              <div className="text-[11px] text-white/70 truncate">
                Pune Inst. of Comp. Tech.
              </div>
            </div>
          </Link>
          <div
            className={`mt-3 inline-flex items-center px-2 py-0.5 border text-[10px] font-medium uppercase tracking-[0.06em] rounded-sm ${roleBadgeClass(
              user.role,
            )}`}
          >
            {roleLabel(user.role)}
          </div>
        </div>

        <nav className="flex-1 px-3 py-5 space-y-5" aria-label="Primary navigation">
          <div>
            <div className="px-2.5 mb-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-white/45">
              Navigation
            </div>
            <ul className="space-y-0.5">
              {items.map(({ to, label, icon: Icon, end }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    end={end}
                    className={({ isActive }) =>
                      [
                        "flex items-center gap-2.5 px-2.5 py-2 text-[13px] rounded border-l-2 transition-colors",
                        isActive
                          ? "bg-white/10 text-white border-gold font-medium"
                          : "text-white/75 border-transparent hover:bg-white/5 hover:text-white",
                      ].join(" ")
                    }
                  >
                    <Icon className="w-4 h-4 shrink-0" strokeWidth={1.5} />
                    <span>{label}</span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        </nav>

        <div className="px-3 py-4 border-t border-white/10 space-y-1">
          <Link
            to="/profile"
            className="flex items-center gap-2.5 px-2.5 py-2 text-[13px] text-white/75 rounded hover:bg-white/5 hover:text-white"
          >
            <UserCircle className="w-4 h-4 shrink-0" strokeWidth={1.5} />
            <span className="truncate">{user.full_name}</span>
          </Link>
          <button
            type="button"
            onClick={() => void handleSignOut()}
            className="w-full flex items-center gap-2.5 px-2.5 py-2 text-[13px] text-white/75 rounded hover:bg-white/5 hover:text-white text-left"
          >
            <LogOut className="w-4 h-4 shrink-0" strokeWidth={1.5} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <div className={`h-[3px] w-full ${accentBarClass(user.role)}`} />

        <header className="h-14 bg-surface border-b border-rule px-6 flex items-center justify-between gap-4">
          <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-[13px] min-w-0">
            {breadcrumbs.map((item, idx) => (
              <span key={`${item.label}-${idx}`} className="flex items-center gap-2 min-w-0">
                {idx > 0 && <span className="text-ink-faint">/</span>}
                {item.to ? (
                  <Link
                    to={item.to}
                    className="text-ink-soft hover:text-navy underline-offset-4 hover:underline truncate"
                  >
                    {item.label}
                  </Link>
                ) : (
                  <span className="text-ink font-medium truncate">{item.label}</span>
                )}
              </span>
            ))}
          </nav>

          <div className="flex items-center gap-3 shrink-0">
            <span className="px-2.5 py-1 text-[11px] font-mono font-medium border border-gold/50 bg-[#faf4e4] text-[#6d5110] rounded-sm">
              Academic Year {currentYear}
            </span>

            <div className="relative">
              <button
                type="button"
                onClick={() => setMenuOpen((prev) => !prev)}
                className="h-8 px-2.5 text-[12px] font-medium border border-rule-strong rounded bg-surface hover:bg-surface-hover text-ink"
              >
                {user.full_name}
              </button>
              {menuOpen && (
                <div
                  className="absolute right-0 mt-1.5 w-48 bg-surface border border-rule-strong rounded py-1 z-40"
                  onMouseLeave={() => setMenuOpen(false)}
                >
                  <Link
                    to="/profile"
                    onClick={() => setMenuOpen(false)}
                    className="block px-3 py-1.5 text-[13px] text-ink hover:bg-surface-hover"
                  >
                    Profile
                  </Link>
                  <Link
                    to="/profile#password"
                    onClick={() => setMenuOpen(false)}
                    className="block px-3 py-1.5 text-[13px] text-ink hover:bg-surface-hover"
                  >
                    Change password
                  </Link>
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      void handleSignOut();
                    }}
                    className="w-full text-left px-3 py-1.5 text-[13px] text-bad hover:bg-surface-hover"
                  >
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 w-full max-w-[1280px] mx-auto px-6 py-7">
          {accessDenied && (
            <div className="mb-5 px-4 py-2.5 text-[13px] bg-[#fdf4f4] border border-bad/40 text-bad rounded">
              {accessDenied}
            </div>
          )}
          {children}
        </main>

        <footer className="border-t border-rule bg-surface/60 px-6 py-3 text-[11px] text-ink-faint flex flex-wrap items-center justify-between gap-2">
          <span>
            Academic Year {currentYear} · POORNA v1.0 · AI suggests. Faculty approves. Every approval
            and assignment is logged.
          </span>
          <Link to="/assumptions" className="hover:text-navy underline underline-offset-4">
            Assumptions &amp; Limitations
          </Link>
        </footer>
      </div>
    </div>
  );
}
