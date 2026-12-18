"use client";

import React, { useState } from "react";
import { History, RotateCcw, Loader2 } from "lucide-react";
import type { RevisionOut } from "@/lib/types";

interface RevisionHistoryDrawerProps {
  revisions: RevisionOut[];
  currentVersion: number;
  loading?: boolean;
  canRollback: boolean;
  onRollback: (revisionId: string, versionNumber: number) => Promise<void>;
}

export function RevisionHistoryDrawer({
  revisions,
  currentVersion,
  loading,
  canRollback,
  onRollback,
}: RevisionHistoryDrawerProps) {
  const [restoringId, setRestoringId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleRestore = async (rev: RevisionOut) => {
    setRestoringId(rev.id);
    setError(null);
    try {
      await onRollback(rev.id, rev.version);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rollback failed");
    } finally {
      setRestoringId(null);
    }
  };

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
        <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
          <History className="h-4 w-4 text-blue-600" />
          <span>Revision History</span>
        </div>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
          Current v{currentVersion}
        </span>
      </div>

      {error && (
        <div className="rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="py-6 text-center text-xs text-slate-500">Loading revision timeline...</div>
      ) : revisions.length === 0 ? (
        <div className="py-6 text-center text-xs text-slate-500">
          No saved revisions yet. Revisions are recorded automatically on every save.
        </div>
      ) : (
        <div className="max-h-[460px] space-y-2.5 overflow-y-auto pr-1">
          {revisions.map((rev) => {
            const changedFields = Object.keys(rev.diff || {});
            const isCurrent = rev.version === currentVersion;
            return (
              <div
                key={rev.id}
                className={`rounded-md border p-3 text-xs ${
                  isCurrent ? "border-blue-200 bg-blue-50/40" : "border-slate-200 bg-slate-50/50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="font-semibold text-slate-900">
                    v{rev.version}
                    {isCurrent && (
                      <span className="ml-1.5 rounded bg-blue-100 px-1.5 py-0.5 text-[10px] text-blue-700">
                        Latest
                      </span>
                    )}
                  </div>
                  {canRollback && !isCurrent && (
                    <button
                      type="button"
                      disabled={restoringId !== null}
                      onClick={() => handleRestore(rev)}
                      className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {restoringId === rev.id ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : (
                        <RotateCcw className="h-3 w-3" />
                      )}
                      <span>Restore</span>
                    </button>
                  )}
                </div>

                <div className="mt-1 text-[11px] text-slate-500">
                  {rev.edited_by_email || "System"} · {new Date(rev.created_at).toLocaleString()}
                </div>

                {rev.reason && (
                  <div className="mt-1.5 text-slate-700">{rev.reason}</div>
                )}

                {changedFields.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {changedFields.slice(0, 6).map((field) => (
                      <span
                        key={field}
                        className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-600 ring-1 ring-slate-200"
                      >
                        {field}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
