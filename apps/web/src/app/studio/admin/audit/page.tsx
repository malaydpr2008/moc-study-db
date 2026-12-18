"use client";

import React, { useEffect, useState, useCallback } from "react";
import { ScrollText, Filter } from "lucide-react";
import { studioFetch, StudioApiError } from "@/lib/api";
import { useStudioAuth } from "@/components/studio/StudioShell";
import type { AuditLogListOut, AuditLogOut } from "@/lib/types";

export default function StudioAdminAuditPage() {
  const { me } = useStudioAuth();
  const [logs, setLogs] = useState<AuditLogOut[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [actionFilter, setActionFilter] = useState("");
  const [targetTypeFilter, setTargetTypeFilter] = useState("");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({ limit: "100" });
      if (actionFilter.trim()) qs.set("action", actionFilter.trim());
      if (targetTypeFilter) qs.set("target_type", targetTypeFilter);
      const res = await studioFetch<AuditLogListOut>(`/api/studio/admin/audit-logs?${qs.toString()}`);
      setLogs(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Failed to load audit logs");
    } finally {
      setLoading(false);
    }
  }, [actionFilter, targetTypeFilter]);

  useEffect(() => {
    if (me?.is_super_admin) {
      void loadLogs();
    }
  }, [me, loadLogs]);

  if (!me?.is_super_admin) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        Super Admin permissions are required to view the append-only Audit Log.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold text-slate-900">
            <ScrollText className="h-5 w-5 text-blue-600" />
            <span>Append-Only Audit Log</span>
          </h1>
          <p className="text-xs text-slate-500">
            Immutable governance record of role grants/revocations, visibility changes, imports, verifications, splits, merges, and rollbacks ({total} entries).
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <Filter className="h-4 w-4 text-slate-400" />
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by action (e.g. rbac.scope, visibility, chunk.split)"
          className="min-w-[260px] flex-1 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
        />
        <select
          value={targetTypeFilter}
          onChange={(e) => setTargetTypeFilter(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">All Target Types</option>
          <option value="user">user</option>
          <option value="user_scope_assignment">user_scope_assignment</option>
          <option value="source_book">source_book</option>
          <option value="topic_chunk">topic_chunk</option>
          <option value="import_job">import_job</option>
        </select>
        <button
          type="button"
          onClick={() => void loadLogs()}
          className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
        >
          Apply
        </button>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        {loading ? (
          <div className="p-8 text-center text-xs text-slate-500">Loading audit events...</div>
        ) : logs.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">No audit entries match your filters.</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
              <tr>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Actor</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Target</th>
                <th className="px-4 py-2.5">IP</th>
                <th className="px-4 py-2.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((row) => {
                const open = expandedId === row.id;
                return (
                  <React.Fragment key={row.id}>
                    <tr className="hover:bg-slate-50/70">
                      <td className="whitespace-nowrap px-4 py-2.5 text-slate-600">
                        {new Date(row.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-800">
                        {row.actor_email || "System"}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="rounded bg-blue-50 px-2 py-0.5 font-mono text-[11px] font-medium text-blue-700">
                          {row.action}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600">
                        {row.target_type}
                        {row.target_id ? `:${row.target_id.slice(0, 8)}` : ""}
                      </td>
                      <td className="px-4 py-2.5 text-slate-500">{row.ip_address || "—"}</td>
                      <td className="px-4 py-2.5">
                        <button
                          type="button"
                          onClick={() => setExpandedId(open ? null : row.id)}
                          className="text-blue-600 hover:underline"
                        >
                          {open ? "Hide" : "Inspect"}
                        </button>
                      </td>
                    </tr>
                    {open && (
                      <tr className="bg-slate-50">
                        <td colSpan={6} className="px-4 py-3">
                          <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-[11px] text-slate-100">
                            {JSON.stringify(row.metadata, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
