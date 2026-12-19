import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { roleHomePath, useAuth } from "../auth/AuthProvider";

interface AssumptionsPayload {
  data_notice: string;
  assumptions: Array<{ id: string; category: string; text: string }>;
  limitations: string[];
  failure_cases: Array<{ id: string; case: string; handling: string }>;
}

export function AssumptionsPage() {
  const { user } = useAuth();
  const query = useQuery({
    queryKey: ["shared-assumptions"],
    queryFn: () => apiRequest<AssumptionsPayload>("/shared/assumptions"),
  });

  const d = query.data;
  const backTo = user ? roleHomePath(user.role) : "/login";

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="h-14 bg-surface border-b border-rule px-6 flex items-center justify-between">
        <span className="font-serif font-semibold text-navy">
          POORNA · Assumptions &amp; Limitations
        </span>
        <Link to={backTo} className="text-[13px] font-medium text-maroon hover:underline">
          ← Back
        </Link>
      </header>

      <main className="max-w-[1040px] mx-auto px-6 py-8 space-y-8">
        <div className="pb-5 border-b border-rule">
          <h1 className="text-[28px] font-semibold text-navy">
            Assumptions, Limitations &amp; Failure Cases
          </h1>
          <p className="text-ink-soft mt-1">{d?.data_notice}</p>
        </div>

        {d && (
          <>
            <section>
              <h2 className="text-[20px] font-semibold text-navy mb-3">1. Assumptions</h2>
              <div className="border border-rule rounded overflow-x-auto bg-surface">
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th className="w-16">ID</th>
                      <th className="w-28">Area</th>
                      <th>Statement</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.assumptions.map((a) => (
                      <tr key={a.id}>
                        <td className="font-mono font-medium text-navy">{a.id}</td>
                        <td className="text-[12px] text-ink-faint">{a.category}</td>
                        <td>{a.text}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section>
              <h2 className="text-[20px] font-semibold text-navy mb-3">2. Limitations</h2>
              <div className="bg-surface border border-rule rounded p-5">
                <ul className="list-disc pl-5 space-y-1.5 text-[13px] text-ink-soft">
                  {d.limitations.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>
            </section>

            <section>
              <h2 className="text-[20px] font-semibold text-navy mb-3">
                3. Failure Cases &amp; System Behaviour
              </h2>
              <div className="border border-rule rounded overflow-x-auto bg-surface">
                <table className="ledger-table">
                  <thead>
                    <tr>
                      <th className="w-16">ID</th>
                      <th className="w-64">Failure Case</th>
                      <th>Detection &amp; Handling</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.failure_cases.map((f) => (
                      <tr key={f.id}>
                        <td className="font-mono font-medium text-navy">{f.id}</td>
                        <td className="font-medium">{f.case}</td>
                        <td className="text-ink-soft">{f.handling}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}

