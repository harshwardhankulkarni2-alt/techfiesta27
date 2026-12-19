import { Link } from "react-router-dom";

import { roleHomePath, useAuth } from "../auth/AuthProvider";

export function NotFoundPage() {
  const { user } = useAuth();
  const target = user ? roleHomePath(user.role) : "/login";

  return (
    <div className="min-h-screen flex items-center justify-center bg-paper p-6">
      <div className="bg-surface border border-rule rounded p-8 max-w-md w-full">
        <h1 className="font-serif text-[24px] font-semibold text-navy">Page not found</h1>
        <p className="text-[13px] text-ink-soft mt-2">
          The requested page does not exist or has moved.
        </p>
        <Link
          to={target}
          className="mt-5 inline-flex items-center h-9 px-4 bg-navy text-white text-[13px] font-medium rounded hover:bg-navy-soft"
        >
          {user ? "Return to dashboard" : "Go to sign in"}
        </Link>
      </div>
    </div>
  );
}
