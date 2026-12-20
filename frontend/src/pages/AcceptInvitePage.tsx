import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  apiRequest,
  ApiError,
  type AuthResponse,
  type InviteStatus,
  type UserRole,
} from "../api/client";
import { roleLabel, useAuth } from "../auth/AuthProvider";
import {
  Button,
  Field,
  formatDate,
  INPUT_CLS,
  StatusBadge,
  useToast,
} from "../components/ui/primitives";

interface InviteDetails {
  email: string;
  full_name: string | null;
  role: UserRole;
  department_id: string;
  department_name: string;
  institution_name: string;
  status: InviteStatus;
  expires_at: string;
}

export function AcceptInvitePage() {
  const { token } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { setSession } = useAuth();
  const { pushToast } = useToast();

  const inviteQuery = useQuery({
    queryKey: ["invite", token],
    queryFn: () => apiRequest<InviteDetails>(`/invites/${token}`),
    enabled: Boolean(token),
    retry: false,
  });

  const [fullName, setFullName] = useState("");
  const [designation, setDesignation] = useState("");
  const [employeeId, setEmployeeId] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const invite = inviteQuery.data;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const auth = await apiRequest<AuthResponse>(`/invites/${token}/accept`, {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName || invite?.full_name || "",
          password,
          designation: designation || null,
          employee_id: employeeId || null,
        }),
      });
      setSession(auth);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["hod-teachers"] }),
        qc.invalidateQueries({ queryKey: ["hod-dashboard"] }),
        qc.invalidateQueries({ queryKey: ["admin-departments"] }),
        qc.invalidateQueries({ queryKey: ["admin-invites"] }),
        qc.invalidateQueries({ queryKey: ["admin-dashboard"] }),
      ]);
      pushToast("Account activated.");
      if (auth.user.role === "hod") {
        navigate("/hod/setup", { replace: true });
      } else {
        navigate("/teacher", { replace: true });
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not activate account.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-paper p-6">
      <div className="w-full max-w-lg bg-surface border border-rule rounded p-7">
        <div className="flex items-center gap-3 pb-4 border-b border-rule">
          <img
            src="/logo.png"
            alt="POORNA logo"
            className="w-10 h-10 rounded-lg object-contain shrink-0"
          />
          <div>
            <div className="font-serif text-[20px] font-semibold text-navy">Accept Invitation</div>
            <div className="text-[12px] text-ink-faint">POORNA Account Activation</div>
          </div>
        </div>

        {inviteQuery.isLoading ? (
          <div className="py-8 text-[13px] text-ink-soft">Validating invitation link…</div>
        ) : inviteQuery.isError || !invite ? (
          <div className="py-6 space-y-4">
            <p className="text-[13px] text-bad">
              {inviteQuery.error instanceof ApiError
                ? inviteQuery.error.message
                : "This invitation link is invalid."}
            </p>
            <Link
              to="/login"
              className="inline-flex items-center h-9 px-4 bg-navy text-white text-[13px] font-medium rounded"
            >
              Go to sign in
            </Link>
          </div>
        ) : invite.status !== "pending" ? (
          <div className="py-6 space-y-4">
            <div className="flex items-center gap-2">
              <StatusBadge status={invite.status} />
              <span className="text-[13px] text-ink-soft">
                This invitation can no longer be used.
              </span>
            </div>
            <p className="text-[13px] text-ink-soft">
              Contact your institution administrator or Head of Department to resend an invite.
            </p>
            <Link
              to="/login"
              className="inline-flex items-center h-9 px-4 bg-navy text-white text-[13px] font-medium rounded"
            >
              Go to sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} className="pt-5 space-y-4">
            <div className="bg-paper border border-rule rounded p-3.5 text-[13px] space-y-1">
              <div>
                <span className="text-ink-faint">Institution: </span>
                <span className="font-medium">{invite.institution_name}</span>
              </div>
              <div>
                <span className="text-ink-faint">Department: </span>
                <span className="font-medium">{invite.department_name}</span>
              </div>
              <div>
                <span className="text-ink-faint">Role: </span>
                <span className="font-medium">{roleLabel(invite.role)}</span>
              </div>
              <div>
                <span className="text-ink-faint">Email: </span>
                <span className="font-mono text-[12px]">{invite.email}</span>
              </div>
              <div className="text-[11px] text-ink-faint">
                Expires {formatDate(invite.expires_at)}
              </div>
            </div>

            {error && (
              <div className="px-3.5 py-2.5 text-[13px] bg-[#fdf4f4] border border-bad/40 text-bad rounded">
                {error}
              </div>
            )}

            <Field label="Full name">
              <input
                required
                className={INPUT_CLS}
                value={fullName || invite.full_name || ""}
                onChange={(e) => setFullName(e.target.value)}
              />
            </Field>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Field label="Designation">
                <input
                  className={INPUT_CLS}
                  value={designation}
                  onChange={(e) => setDesignation(e.target.value)}
                  placeholder="Assistant Professor"
                />
              </Field>
              <Field label="Employee ID">
                <input
                  className={INPUT_CLS}
                  value={employeeId}
                  onChange={(e) => setEmployeeId(e.target.value)}
                  placeholder="EMP-104"
                />
              </Field>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Field label="Password" hint="Minimum 8 characters">
                <input
                  required
                  minLength={8}
                  type="password"
                  className={INPUT_CLS}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              <Field label="Confirm password">
                <input
                  required
                  minLength={8}
                  type="password"
                  className={INPUT_CLS}
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                />
              </Field>
            </div>

            <div className="flex items-center justify-between pt-2">
              <Link to="/login" className="text-[12px] text-ink-soft hover:text-navy underline">
                Back to sign in
              </Link>
              <Button type="submit" loading={submitting}>
                Activate account
              </Button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

