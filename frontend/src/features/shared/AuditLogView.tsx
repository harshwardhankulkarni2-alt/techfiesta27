import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { apiRequest, type AuditLogItem } from "../../api/client";
import {
  Button,
  Drawer,
  formatDateTime,
  INPUT_CLS,
} from "../../components/ui/primitives";

export function AuditLogView({ endpoint, queryKey }: { endpoint: string; queryKey: string }) {
  const [actionFilter, setActionFilter] = useState("");
  const [selected, setSelected] = useState<AuditLogItem | null>(null);

  const query = useQuery({
    queryKey: [queryKey, actionFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (actionFilter.trim()) params.set("action", actionFilter.trim());
      const qs = params.toString();
      return apiRequest<AuditLogItem[]>(`${endpoint}${qs ? `?${qs}` : ""}`);
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by action (e.g. invite, subject, settings)"
          className={`${INPUT_CLS} max-w-sm`}
        />
        {actionFilter && (
          <Button variant="secondary" size="sm" onClick={() => setActionFilter("")}>
            Clear filter
          </Button>
        )}
      </div>

      <div className="border border-rule rounded overflow-x-auto bg-surface">
        {query.isLoading ? (
          <div className="p-5 text-[13px] text-ink-soft">Loading audit log…</div>
        ) : query.isError ? (
          <div className="p-5 text-[13px] text-bad flex items-center justify-between">
            <span>Could not load audit log.</span>
            <Button size="sm" variant="secondary" onClick={() => void query.refetch()}>
              Retry
            </Button>
          </div>
        ) : !query.data?.length ? (
          <div className="p-6 text-[13px] text-ink-soft">No matching audit entries.</div>
        ) : (
          <table className="ledger-table">
            <thead>
              <tr>
                <th className="w-44">Timestamp</th>
                <th className="w-44">Actor</th>
                <th className="w-28">Role</th>
                <th>Action</th>
                <th className="w-36">Entity</th>
              </tr>
            </thead>
            <tbody>
              {query.data.map((row) => (
                <tr
                  key={row.id}
                  onClick={() => setSelected(row)}
                  className="cursor-pointer"
                >
                  <td className="font-mono text-[12px] text-ink-soft tabular-nums whitespace-nowrap">
                    {formatDateTime(row.created_at)}
                  </td>
                  <td className="font-medium">{row.actor_name ?? "System"}</td>
                  <td className="text-[12px] text-ink-soft">{row.actor_role ?? "—"}</td>
                  <td className="font-mono text-[12px] text-navy">{row.action}</td>
                  <td className="text-[12px] text-ink-soft">{row.entity_type}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <Drawer
        open={Boolean(selected)}
        title="Audit Entry Details"
        onClose={() => setSelected(null)}
      >
        {selected && (
          <div className="space-y-5 text-[13px]">
            <dl className="grid grid-cols-2 gap-3 border-b border-rule pb-4">
              <div>
                <dt className="label-caps">Action</dt>
                <dd className="font-mono text-navy mt-0.5">{selected.action}</dd>
              </div>
              <div>
                <dt className="label-caps">Timestamp</dt>
                <dd className="font-mono text-[12px] mt-0.5">
                  {formatDateTime(selected.created_at)}
                </dd>
              </div>
              <div>
                <dt className="label-caps">Actor</dt>
                <dd className="mt-0.5">{selected.actor_name ?? "System"}</dd>
              </div>
              <div>
                <dt className="label-caps">Role</dt>
                <dd className="mt-0.5">{selected.actor_role ?? "—"}</dd>
              </div>
              <div>
                <dt className="label-caps">Entity</dt>
                <dd className="mt-0.5">{selected.entity_type}</dd>
              </div>
              <div>
                <dt className="label-caps">Entity ID</dt>
                <dd className="font-mono text-[11px] break-all mt-0.5">
                  {selected.entity_id ?? "—"}
                </dd>
              </div>
            </dl>

            <div>
              <div className="label-caps mb-1.5">Before</div>
              <pre className="p-3 bg-paper border border-rule rounded text-[11px] font-mono overflow-x-auto">
                {selected.before ? JSON.stringify(selected.before, null, 2) : "—"}
              </pre>
            </div>
            <div>
              <div className="label-caps mb-1.5">After</div>
              <pre className="p-3 bg-paper border border-rule rounded text-[11px] font-mono overflow-x-auto">
                {selected.after ? JSON.stringify(selected.after, null, 2) : "—"}
              </pre>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}

