import { Link } from "react-router-dom";

import { roleHomePath, useAuth } from "../auth/AuthProvider";

const PALETTE = [
  { name: "Paper", token: "--paper", hex: "#FAF8F3" },
  { name: "Surface", token: "--surface", hex: "#FFFFFF" },
  { name: "Ink", token: "--ink", hex: "#1B1F2A" },
  { name: "Rule", token: "--rule", hex: "#DDD7CA" },
  { name: "Navy", token: "--navy", hex: "#17253F" },
  { name: "HoD Teal", token: "--role-hod", hex: "#1F5F5B" },
  { name: "Maroon", token: "--maroon", hex: "#7B1E2B" },
  { name: "Gold", token: "--gold", hex: "#A8801F" },
];

const LEVELS = [
  { level: 0, label: "Below 50%", hex: "#A12A2A", bg: "bg-level-0" },
  { level: 1, label: "50% – 59%", hex: "#D08A2E", bg: "bg-level-1" },
  { level: 2, label: "60% – 69%", hex: "#7FA05A", bg: "bg-level-2" },
  { level: 3, label: "70% and above", hex: "#2F6B4F", bg: "bg-level-3" },
];

export function DesignSystemPage() {
  const { user } = useAuth();
  const backPath = user ? roleHomePath(user.role) : "/login";

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="h-14 bg-surface border-b border-rule px-6 flex items-center justify-between">
        <span className="font-serif font-semibold text-navy">POORNA · Design Register</span>
        <Link to={backPath} className="text-[13px] font-medium text-maroon hover:underline">
          ← Back
        </Link>
      </header>
      <main className="max-w-[1080px] mx-auto px-6 py-8 space-y-8">
        <div className="pb-5 border-b border-rule">
          <h1 className="text-[28px] font-semibold text-navy">Design Register</h1>
          <p className="text-ink-soft mt-1">
            Offline typography, institutional colour tokens, and attainment scale.
          </p>
        </div>

        <section>
          <h2 className="text-[20px] font-semibold text-navy mb-3">Typography</h2>
          <div className="border border-rule bg-surface rounded overflow-x-auto">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-40">Role</th>
                  <th className="w-48">Family</th>
                  <th>Specimen</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td className="label-caps">Headings</td>
                  <td className="font-mono text-[12px]">Source Serif 4</td>
                  <td className="font-serif text-[22px] font-semibold text-navy">
                    Outcome-Based Education Attainment Register
                  </td>
                </tr>
                <tr>
                  <td className="label-caps">UI / Body</td>
                  <td className="font-mono text-[12px]">IBM Plex Sans</td>
                  <td>AI suggests. Faculty approves. Every approval and assignment is logged.</td>
                </tr>
                <tr>
                  <td className="label-caps">Codes / Numbers</td>
                  <td className="font-mono text-[12px]">IBM Plex Mono</td>
                  <td className="font-mono text-[13px] tabular-nums">
                    IT301 · CO1 → PO1 (3) · Direct 1.60 · Indirect 2.40 · Final 1.76
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h2 className="text-[20px] font-semibold text-navy mb-3">Colour Tokens</h2>
          <div className="border border-rule bg-surface rounded overflow-x-auto">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-20">Swatch</th>
                  <th>Name</th>
                  <th>CSS Variable</th>
                  <th>Hex</th>
                </tr>
              </thead>
              <tbody>
                {PALETTE.map((item) => (
                  <tr key={item.token}>
                    <td>
                      <div
                        className="w-10 h-6 border border-rule-strong rounded-sm"
                        style={{ backgroundColor: item.hex }}
                      />
                    </td>
                    <td className="font-medium">{item.name}</td>
                    <td className="font-mono text-[12px] text-ink-soft">{item.token}</td>
                    <td className="font-mono text-[12px] tabular-nums">{item.hex}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <h2 className="text-[20px] font-semibold text-navy mb-3">Attainment Level Scale</h2>
          <div className="border border-rule bg-surface rounded overflow-x-auto">
            <table className="ledger-table">
              <thead>
                <tr>
                  <th className="w-28">Level Cell</th>
                  <th>Threshold Band</th>
                  <th>Hex</th>
                </tr>
              </thead>
              <tbody>
                {LEVELS.map((lvl) => (
                  <tr key={lvl.level}>
                    <td>
                      <span
                        className={`inline-flex items-center justify-center w-9 h-7 text-white font-mono font-medium text-[13px] rounded-sm tabular-nums ${lvl.bg}`}
                      >
                        {lvl.level}
                      </span>
                    </td>
                    <td>{lvl.label}</td>
                    <td className="font-mono text-[12px] tabular-nums">{lvl.hex}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  );
}
