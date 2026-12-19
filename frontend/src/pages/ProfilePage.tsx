import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { apiRequest, ApiError } from "../api/client";
import { roleLabel, useAuth } from "../auth/AuthProvider";
import { AppShell } from "../components/layout/AppShell";
import {
  Button,
  Field,
  INPUT_CLS,
  PageHeader,
  useToast,
} from "../components/ui/primitives";

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [designation, setDesignation] = useState(user?.designation ?? "");
  const [savingProfile, setSavingProfile] = useState(false);

  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [savingPwd, setSavingPwd] = useState(false);
  const [pwdError, setPwdError] = useState<string | null>(null);

  if (!user) return null;

  const saveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      await apiRequest("/me/profile", {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName, designation }),
      });
      await refreshUser();
      pushToast("Profile updated.");
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Could not update profile.", "error");
    } finally {
      setSavingProfile(false);
    }
  };

  const changePassword = async (e: FormEvent) => {
    e.preventDefault();
    setPwdError(null);
    setSavingPwd(true);
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
      });
      setOldPassword("");
      setNewPassword("");
      pushToast("Password updated.");
    } catch (err) {
      setPwdError(err instanceof ApiError ? err.message : "Could not update password.");
    } finally {
      setSavingPwd(false);
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: "Profile" }]}>
      <PageHeader
        title="Profile & Account"
        description={`${user.email} · ${roleLabel(user.role)}`}
        actions={
          <Button variant="secondary" onClick={() => navigate(-1)}>
            Back
          </Button>
        }
      />

      <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form
          onSubmit={(e) => void saveProfile(e)}
          className="bg-surface border border-rule rounded p-6 space-y-4"
        >
          <h2 className="font-serif text-[18px] font-semibold text-navy">Personal Details</h2>
          <Field label="Full name">
            <input
              required
              className={INPUT_CLS}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </Field>
          <Field label="Designation">
            <input
              className={INPUT_CLS}
              value={designation}
              onChange={(e) => setDesignation(e.target.value)}
              placeholder="Associate Professor"
            />
          </Field>
          <Field label="Email (read-only)">
            <input readOnly className={`${INPUT_CLS} bg-paper text-ink-soft`} value={user.email} />
          </Field>
          <div className="pt-2">
            <Button type="submit" loading={savingProfile}>
              Save profile
            </Button>
          </div>
        </form>

        <form
          id="password"
          onSubmit={(e) => void changePassword(e)}
          className="bg-surface border border-rule rounded p-6 space-y-4"
        >
          <h2 className="font-serif text-[18px] font-semibold text-navy">Change Password</h2>
          {pwdError && (
            <div className="px-3 py-2 text-[13px] bg-[#fdf4f4] border border-bad/40 text-bad rounded">
              {pwdError}
            </div>
          )}
          <Field label="Current password">
            <input
              required
              type="password"
              className={INPUT_CLS}
              value={oldPassword}
              onChange={(e) => setOldPassword(e.target.value)}
            />
          </Field>
          <Field label="New password" hint="Minimum 8 characters">
            <input
              required
              minLength={8}
              type="password"
              className={INPUT_CLS}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </Field>
          <div className="pt-2">
            <Button type="submit" loading={savingPwd}>
              Update password
            </Button>
          </div>
        </form>
      </div>
    </AppShell>
  );
}

