import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import type { UserRole } from "../api/client";
import { roleHomePath, useAuth } from "./AuthProvider";

interface RequireRoleProps {
  roles?: UserRole[];
  children: ReactNode;
}

export function RequireRole({ roles, children }: RequireRoleProps) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper text-ink-soft text-[13px]">
        Loading session…
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (roles && !roles.includes(user.role)) {
    return (
      <Navigate
        to={roleHomePath(user.role)}
        state={{ accessDenied: "You don't have access to that page." }}
        replace
      />
    );
  }

  return <>{children}</>;
}

