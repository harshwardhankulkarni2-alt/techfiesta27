import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export function levelColor(level: number | null | undefined): string {
  if (level === null || level === undefined) return "#7B8190";
  if (level >= 2.5) return "#2F6B4F";
  if (level >= 1.75) return "#7FA05A";
  if (level >= 1.0) return "#D08A2E";
  return "#A12A2A";
}

export function LevelCell({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) {
    return (
      <span className="inline-flex items-center justify-center min-w-[44px] h-6 px-1.5 text-[11px] font-mono bg-paper border border-rule text-ink-faint rounded-sm">
        N/A
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center justify-center min-w-[44px] h-6 px-1.5 text-[12px] font-mono font-medium text-white rounded-sm tabular-nums"
      style={{ backgroundColor: levelColor(value) }}
    >
      {value.toFixed(2)}
    </span>
  );
}

export function ConfidenceChip({ confidence }: { confidence: number }) {
  const pct = Math.round(confidence * 100);
  const label = confidence >= 0.8 ? "High" : confidence >= 0.5 ? "Review" : "Low";
  const cls =
    confidence >= 0.8
      ? "bg-[#eaf2ed] text-ok border-ok/35"
      : confidence >= 0.5
        ? "bg-[#faf4e4] text-[#6d5110] border-gold/45"
        : "bg-[#f7ecec] text-bad border-bad/40";
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-mono border rounded-sm whitespace-nowrap ${cls}`}
    >
      {label} · {pct}%
    </span>
  );
}

export function SourceBadge({ source }: { source: string }) {
  const map: Record<string, { label: string; cls: string }> = {
    live: { label: "Gemini live", cls: "bg-[#eaf2ed] text-ok border-ok/35" },
    cache: { label: "Cached response", cls: "bg-[#eef3f8] text-info border-info/35" },
    mock: {
      label: "Sample response (offline)",
      cls: "bg-[#faf4e4] text-[#6d5110] border-gold/45",
    },
  };
  const info = map[source] ?? map.mock;
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-medium border rounded-sm whitespace-nowrap ${info.cls}`}
    >
      {info.label}
    </span>
  );
}

export function AiStatusBadge({ liveAvailable }: { liveAvailable: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 text-[11px] font-medium border rounded-sm whitespace-nowrap ${
        liveAvailable
          ? "bg-[#eaf2ed] text-ok border-ok/35"
          : "bg-[#faf4e4] text-[#6d5110] border-gold/45"
      }`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${liveAvailable ? "bg-ok" : "bg-[#b07d1b]"}`}
        aria-hidden="true"
      />
      {liveAvailable ? "Gemini Live" : "AI Offline"}
    </span>
  );
}

export function CoAttainmentBarChart({
  data,
  target = 2.0,
  caption = "Figure 1. Course Outcome (CO) attainment against target level.",
}: {
  data: Array<{ co: string; final_level: number | null }>;
  target?: number;
  caption?: string;
}) {
  const [showTable, setShowTable] = useState(false);
  const chartData = data.map((d) => ({ co: d.co, level: d.final_level ?? 0, raw: d.final_level }));

  return (
    <div className="bg-surface border border-rule rounded p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12px] text-ink-soft">{caption}</span>
        <button
          type="button"
          onClick={() => setShowTable((p) => !p)}
          className="text-[11px] font-medium text-navy underline underline-offset-4 hover:text-maroon"
        >
          {showTable ? "View chart" : "View data table"}
        </button>
      </div>

      {showTable ? (
        <table className="ledger-table">
          <thead>
            <tr>
              <th>CO</th>
              <th>Final Attainment (0–3)</th>
              <th>Target</th>
            </tr>
          </thead>
          <tbody>
            {chartData.map((r) => (
              <tr key={r.co}>
                <td className="font-mono font-medium">{r.co}</td>
                <td className="font-mono tabular-nums">
                  {r.raw !== null ? r.raw.toFixed(2) : "N/A"}
                </td>
                <td className="font-mono tabular-nums">{target.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="h-[240px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} layout="vertical" margin={{ left: 8, right: 20 }}>
              <CartesianGrid stroke="#E6E1D6" strokeDasharray="3 3" horizontal={false} />
              <XAxis type="number" domain={[0, 3]} tick={{ fontSize: 11, fill: "#4A5160" }} />
              <YAxis
                type="category"
                dataKey="co"
                width={48}
                tick={{ fontSize: 12, fill: "#17253F" }}
              />
              <Tooltip formatter={(val) => (typeof val === "number" ? val.toFixed(2) : String(val ?? ""))} />
              <ReferenceLine
                x={target}
                stroke="#7B1E2B"
                strokeDasharray="4 4"
                label={{ value: `Target ${target}`, position: "top", fontSize: 10, fill: "#7B1E2B" }}
              />
              <Bar dataKey="level" barSize={22} radius={[0, 2, 2, 0]}>
                {chartData.map((entry) => (
                  <Cell key={entry.co} fill={levelColor(entry.raw)} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

export function PoRadarChart({
  data,
  target = 2.0,
  caption = "Figure 2. Program Outcome (PO / PSO) attainment against target ring.",
}: {
  data: Array<{ label: string; value: number }>;
  target?: number;
  caption?: string;
}) {
  const [showTable, setShowTable] = useState(false);
  const chartData = data.map((d) => ({ ...d, target }));

  return (
    <div className="bg-surface border border-rule rounded p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12px] text-ink-soft">{caption}</span>
        <button
          type="button"
          onClick={() => setShowTable((p) => !p)}
          className="text-[11px] font-medium text-navy underline underline-offset-4 hover:text-maroon"
        >
          {showTable ? "View chart" : "View data table"}
        </button>
      </div>

      {showTable ? (
        <table className="ledger-table">
          <thead>
            <tr>
              <th>Outcome</th>
              <th>Level (0–3)</th>
              <th>Target</th>
            </tr>
          </thead>
          <tbody>
            {chartData.map((r) => (
              <tr key={r.label}>
                <td className="font-mono font-medium">{r.label}</td>
                <td className="font-mono tabular-nums">{r.value.toFixed(2)}</td>
                <td className="font-mono tabular-nums">{target.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : data.length < 3 ? (
        <div className="py-10 text-center text-[13px] text-ink-soft">
          Map at least 3 POs/PSOs with attainment values to render the radar chart.
        </div>
      ) : (
        <div className="h-[260px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart data={chartData}>
              <PolarGrid stroke="#DDD7CA" />
              <PolarAngleAxis dataKey="label" tick={{ fontSize: 11, fill: "#17253F" }} />
              <PolarRadiusAxis domain={[0, 3]} tick={{ fontSize: 10, fill: "#7B8190" }} />
              <Radar
                name="Attainment"
                dataKey="value"
                stroke="#17253F"
                fill="#17253F"
                fillOpacity={0.18}
              />
              <Radar
                name={`Target (${target})`}
                dataKey="target"
                stroke="#7B1E2B"
                strokeDasharray="4 4"
                fill="none"
              />
              <Tooltip />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
