import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";

import { apiRequest, ApiError, type AuthResponse } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import { Button, Field, INPUT_CLS, useToast } from "../components/ui/primitives";

export function SetupPage() {
  const navigate = useNavigate();
  const { setSession } = useAuth();
  const { pushToast } = useToast();

  const statusQuery = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => apiRequest<{ needs_setup: boolean }>("/setup/status"),
  });

  const [form, setForm] = useState({
    institution_name: "Pune Institute of Computer Technology",
    short_name: "PICT",
    city: "Pune",
    state: "Maharashtra",
    affiliating_university: "Savitribai Phule Pune University",
    established_year: "1998",
    academic_year_label: "2026-27",
    academic_year_start: "2026-07-01",
    academic_year_end: "2027-06-30",
    admin_full_name: "",
    admin_email: "",
    admin_password: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (statusQuery.isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-paper text-ink-soft text-[13px]">
        Checking setup status…
      </div>
    );
  }

  if (statusQuery.data && !statusQuery.data.needs_setup) {
    return <Navigate to="/login" replace />;
  }

  const update = (key: keyof typeof form, value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const auth = await apiRequest<AuthResponse>("/setup/bootstrap", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          established_year: form.established_year ? Number(form.established_year) : null,
        }),
      });
      setSession(auth);
      pushToast("Institution created. Signed in as Super Admin.");
      navigate("/admin", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not complete setup.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-paper">
      <div className="lg:col-span-4 bg-navy text-paper p-10 flex flex-col justify-between">
        <div>
          <div className="w-11 h-11 rounded-full bg-maroon flex items-center justify-center font-serif font-bold text-sm border border-white/20">
            PICT
          </div>
          <h1 className="font-serif text-[30px] font-semibold text-white mt-6 leading-tight">
            First-Run Institution Setup
          </h1>
          <p className="text-white/75 text-[14px] mt-3 leading-relaxed">
            Configure your institution profile, initial academic year, and Super Admin account to
            begin onboarding Heads of Department and faculty.
          </p>
        </div>
        <div className="text-[11px] text-white/55 border-t border-white/15 pt-4">
          POORNA · AI suggests. Faculty approves. Every approval and assignment is logged.
        </div>
      </div>

      <div className="lg:col-span-8 flex items-center justify-center p-8">
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="w-full max-w-2xl bg-surface border border-rule rounded p-7 space-y-6"
        >
          <div>
            <h2 className="font-serif text-[22px] font-semibold text-navy">
              Create institution
            </h2>
            <p className="text-[13px] text-ink-soft mt-1">
              This screen is available only once when no user accounts exist.
            </p>
          </div>

          {error && (
            <div className="px-3.5 py-2.5 text-[13px] bg-[#fdf4f4] border border-bad/40 text-bad rounded">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <Field label="Institution name">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.institution_name}
                  onChange={(e) => update("institution_name", e.target.value)}
                />
              </Field>
            </div>
            <Field label="Short name">
              <input
                required
                className={INPUT_CLS}
                value={form.short_name}
                onChange={(e) => update("short_name", e.target.value)}
              />
            </Field>
            <Field label="Established year">
              <input
                type="number"
                className={INPUT_CLS}
                value={form.established_year}
                onChange={(e) => update("established_year", e.target.value)}
              />
            </Field>
            <Field label="City">
              <input
                required
                className={INPUT_CLS}
                value={form.city}
                onChange={(e) => update("city", e.target.value)}
              />
            </Field>
            <Field label="State">
              <input
                required
                className={INPUT_CLS}
                value={form.state}
                onChange={(e) => update("state", e.target.value)}
              />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Affiliating university">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.affiliating_university}
                  onChange={(e) => update("affiliating_university", e.target.value)}
                />
              </Field>
            </div>
          </div>

          <div className="border-t border-rule pt-5">
            <div className="label-caps mb-3">Initial Academic Year</div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <Field label="Label">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.academic_year_label}
                  onChange={(e) => update("academic_year_label", e.target.value)}
                  placeholder="2026-27"
                />
              </Field>
              <Field label="Start date">
                <input
                  required
                  type="date"
                  className={INPUT_CLS}
                  value={form.academic_year_start}
                  onChange={(e) => update("academic_year_start", e.target.value)}
                />
              </Field>
              <Field label="End date">
                <input
                  required
                  type="date"
                  className={INPUT_CLS}
                  value={form.academic_year_end}
                  onChange={(e) => update("academic_year_end", e.target.value)}
                />
              </Field>
            </div>
          </div>

          <div className="border-t border-rule pt-5">
            <div className="label-caps mb-3">Super Admin Account</div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <Field label="Full name">
                <input
                  required
                  className={INPUT_CLS}
                  value={form.admin_full_name}
                  onChange={(e) => update("admin_full_name", e.target.value)}
                  placeholder="Dr. Meera Kulkarni"
                />
              </Field>
              <Field label="Email">
                <input
                  required
                  type="email"
                  className={INPUT_CLS}
                  value={form.admin_email}
                  onChange={(e) => update("admin_email", e.target.value)}
                  placeholder="admin@pict.edu"
                />
              </Field>
              <div className="sm:col-span-2">
                <Field label="Password" hint="Minimum 8 characters">
                  <input
                    required
                    minLength={8}
                    type="password"
                    className={INPUT_CLS}
                    value={form.admin_password}
                    onChange={(e) => update("admin_password", e.target.value)}
                  />
                </Field>
              </div>
            </div>
          </div>

          <div className="flex justify-end pt-2">
            <Button type="submit" loading={submitting}>
              Create institution
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}

