import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { apiRequest, ApiError, type AuthResponse } from "../api/client";
import { roleHomePath, useAuth } from "../auth/AuthProvider";
import { Button, Field, INPUT_CLS } from "../components/ui/primitives";

export function LoginPage() {
  const { user, setSession } = useAuth();
  const navigate = useNavigate();

  const setupQuery = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => apiRequest<{ needs_setup: boolean }>("/setup/status"),
    retry: 0,
  });

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showDemo, setShowDemo] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const DEMO_ACCOUNTS = [
    { role: "Super Admin", name: "Dr. Meera Kulkarni", email: "admin@pict.edu" },
    { role: "HoD (IT)", name: "Dr. Rajendra Patwardhan", email: "hod.it@pict.edu" },
    { role: "HoD (CE)", name: "Dr. Sunanda Deshpande", email: "hod.ce@pict.edu" },
    { role: "Faculty (IT301)", name: "Prof. Anita Joshi", email: "anita.joshi@pict.edu" },
    { role: "Faculty (IT302/303)", name: "Prof. Vivek Sathe", email: "vivek.sathe@pict.edu" },
  ];

  if (user) {
    return <Navigate to={roleHomePath(user.role)} replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const auth = await apiRequest<AuthResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setSession(auth);
      navigate(roleHomePath(auth.user.role), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-paper">
      <div className="lg:col-span-5 bg-navy text-paper p-10 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-maroon flex items-center justify-center font-serif font-bold text-xs border border-white/20">
              PICT
            </div>
            <div>
              <div className="font-serif text-lg font-semibold text-white">POORNA</div>
              <div className="text-[12px] text-white/70">Outcome-Based Education Portal</div>
            </div>
          </div>

          <h1 className="font-serif text-[32px] font-semibold text-white mt-14 leading-tight">
            Academic Records &amp; Outcome Attainment Register
          </h1>
          <p className="text-white/75 text-[14px] mt-4 leading-relaxed max-w-md">
            Structured review for Course Outcomes, CO–PO–PSO mappings, assessment coverage, and
            continuous improvement cycles across departments.
          </p>
        </div>

        <div className="text-[11px] text-white/55 border-t border-white/15 pt-4">
          AI suggests. Faculty approves. Every approval and assignment is logged.
        </div>
      </div>

      <div className="lg:col-span-7 flex items-center justify-center p-8">
        <div className="w-full max-w-md space-y-5">
          {setupQuery.data?.needs_setup && (
            <div className="bg-[#faf4e4] border border-gold/50 rounded p-4 text-[13px] text-[#5e460d] flex items-center justify-between gap-3">
              <span>No institution configured yet.</span>
              <Link
                to="/setup"
                className="font-medium underline underline-offset-4 hover:text-navy whitespace-nowrap"
              >
                Run first-time setup →
              </Link>
            </div>
          )}

          <form
            onSubmit={(e) => void handleSubmit(e)}
            className="bg-surface border border-rule rounded p-7 space-y-5"
          >
            <div>
              <h2 className="font-serif text-[24px] font-semibold text-navy">Sign in</h2>
              <p className="text-[13px] text-ink-soft mt-1">
                Use your institutional email and password.
              </p>
            </div>

            {error && (
              <div className="px-3.5 py-2.5 text-[13px] bg-[#fdf4f4] border border-bad/40 text-bad rounded">
                {error}
              </div>
            )}

            <Field label="Email address">
              <input
                type="email"
                required
                autoComplete="email"
                className={INPUT_CLS}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@pict.edu"
              />
            </Field>

            <Field label="Password">
              <input
                type="password"
                required
                autoComplete="current-password"
                className={INPUT_CLS}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>

            <Button type="submit" loading={submitting} className="w-full">
              Sign in
            </Button>
          </form>

          <div className="bg-surface border border-rule rounded p-3">
            <button
              type="button"
              onClick={() => setShowDemo((p) => !p)}
              className="w-full text-left text-[12px] font-medium text-navy flex items-center justify-between"
            >
              <span>Use seeded demo accounts (password: Poorna@2027)</span>
              <span className="font-mono">{showDemo ? "−" : "+"}</span>
            </button>
            {showDemo && (
              <div className="mt-2.5 divide-y divide-rule text-[12px]">
                {DEMO_ACCOUNTS.map((acc) => (
                  <div key={acc.email} className="py-1.5 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="font-medium truncate">{acc.role} — {acc.name}</div>
                      <div className="font-mono text-[11px] text-ink-faint truncate">{acc.email}</div>
                    </div>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setEmail(acc.email);
                        setPassword("Poorna@2027");
                      }}
                    >
                      Fill
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="text-[12px] text-ink-faint flex items-center justify-center gap-4">
            <Link to="/assumptions" className="hover:text-navy underline underline-offset-4">
              Assumptions &amp; Limitations
            </Link>
            <Link to="/design-register" className="hover:text-navy underline underline-offset-4">
              Design Register
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

