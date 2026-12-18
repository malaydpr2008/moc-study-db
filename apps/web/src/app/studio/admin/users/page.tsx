"use client";

import React, { useEffect, useState, useCallback } from "react";
import { UserPlus, Shield, Ban, CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { studioFetch, StudioApiError } from "@/lib/api";
import { useStudioAuth } from "@/components/studio/StudioShell";
import type {
  RoleOut,
  ScopeAssignmentOut,
  StudioUserListOut,
  StudioUserOut,
  TaxonomyNodeOut,
} from "@/lib/types";

function flattenNodes(nodes: TaxonomyNodeOut[], depth = 0): Array<{ id: string; label: string }> {
  const out: Array<{ id: string; label: string }> = [];
  for (const n of nodes) {
    out.push({ id: n.id, label: `${"— ".repeat(depth)}${n.name_en || n.name} (${n.code})` });
    if (n.children?.length) out.push(...flattenNodes(n.children, depth + 1));
  }
  return out;
}

export default function StudioAdminUsersPage() {
  const { me } = useStudioAuth();
  const [users, setUsers] = useState<StudioUserOut[]>([]);
  const [roles, setRoles] = useState<RoleOut[]>([]);
  const [taxonomyNodes, setTaxonomyNodes] = useState<Array<{ id: string; label: string }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create user form
  const [newUsername, setNewUsername] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newFirstName, setNewFirstName] = useState("");
  const [newLastName, setNewLastName] = useState("");
  const [creating, setCreating] = useState(false);

  // Grant scope form
  const [grantTargetUser, setGrantTargetUser] = useState<StudioUserOut | null>(null);
  const [grantRoleSlug, setGrantRoleSlug] = useState("ingestion_operator");
  const [grantNodeId, setGrantNodeId] = useState("");
  const [grantExpiresAt, setGrantExpiresAt] = useState("");
  const [grantSelfPublish, setGrantSelfPublish] = useState(false);
  const [grantNotes, setGrantNotes] = useState("");
  const [granting, setGranting] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [usersRes, rolesRes, taxRes] = await Promise.all([
        studioFetch<StudioUserListOut>("/api/studio/admin/users?limit=100"),
        studioFetch<RoleOut[]>("/api/studio/admin/roles"),
        studioFetch<{ items?: TaxonomyNodeOut[] } | TaxonomyNodeOut[]>("/api/v1/taxonomy/tree"),
      ]);
      setUsers(usersRes.items);
      setRoles(rolesRes);
      const nodes = Array.isArray(taxRes) ? taxRes : taxRes.items || [];
      setTaxonomyNodes(flattenNodes(nodes));
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Failed to load RBAC admin data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (me?.is_super_admin) {
      void loadAll();
    }
  }, [me, loadAll]);

  if (!me?.is_super_admin) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        Super Admin permissions are required to manage users and scoped roles.
      </div>
    );
  }

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    setNotice(null);
    try {
      await studioFetch<StudioUserOut>("/api/studio/admin/users", {
        method: "POST",
        body: JSON.stringify({
          username: newUsername,
          email: newEmail,
          password: newPassword,
          first_name: newFirstName,
          last_name: newLastName,
          is_active: true,
        }),
      });
      setNewUsername("");
      setNewEmail("");
      setNewPassword("");
      setNewFirstName("");
      setNewLastName("");
      setNotice("Staff user created with zero default scopes (least privilege).");
      await loadAll();
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Failed to create user");
    } finally {
      setCreating(false);
    }
  };

  const handleToggleActive = async (user: StudioUserOut) => {
    setError(null);
    setNotice(null);
    try {
      await studioFetch<StudioUserOut>(`/api/studio/admin/users/${user.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !user.is_active }),
      });
      setNotice(`Updated ${user.email} active status.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Failed to update user");
    }
  };

  const handleGrantScope = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!grantTargetUser) return;
    setGranting(true);
    setError(null);
    setNotice(null);
    try {
      await studioFetch<ScopeAssignmentOut>(
        `/api/studio/admin/users/${grantTargetUser.id}/assignments`,
        {
          method: "POST",
          body: JSON.stringify({
            role_slug: grantRoleSlug,
            taxonomy_node_id: grantNodeId || null,
            can_self_publish: grantSelfPublish,
            expires_at: grantExpiresAt ? new Date(grantExpiresAt).toISOString() : null,
            notes: grantNotes,
          }),
        }
      );
      setNotice(`Granted ${grantRoleSlug} scope to ${grantTargetUser.email}.`);
      setGrantTargetUser(null);
      setGrantNodeId("");
      setGrantExpiresAt("");
      setGrantSelfPublish(false);
      setGrantNotes("");
      await loadAll();
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Failed to grant scope");
    } finally {
      setGranting(false);
    }
  };

  const handleRevoke = async (assignment: ScopeAssignmentOut) => {
    const confirmed = window.confirm(
      `Revoke ${assignment.role_name} (${assignment.taxonomy_node_name || "Global"}) immediately?`
    );
    if (!confirmed) return;
    setError(null);
    setNotice(null);
    try {
      await studioFetch<ScopeAssignmentOut>(
        `/api/studio/admin/assignments/${assignment.id}/revoke`,
        {
          method: "POST",
          body: JSON.stringify({ reason: "Revoked in Studio Admin UI" }),
        }
      );
      setNotice("Scope assignment revoked immediately.");
      await loadAll();
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Failed to revoke scope");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Users & Scoped RBAC Management</h1>
        <p className="text-xs text-slate-500">
          Create staff accounts (zero access by default), grant curriculum-scoped roles, configure separation of duties, and revoke access instantly.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      {/* Create Staff User Card */}
      <form
        onSubmit={handleCreateUser}
        className="rounded-xl border border-slate-200 bg-white p-4"
      >
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <UserPlus className="h-4 w-4 text-blue-600" />
          <span>Create Staff Account</span>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
          <input
            type="text"
            required
            value={newUsername}
            onChange={(e) => setNewUsername(e.target.value)}
            placeholder="Username"
            className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <input
            type="email"
            required
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            placeholder="Email"
            className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <input
            type="password"
            required
            minLength={6}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="Temporary password"
            className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <input
            type="text"
            value={newFirstName}
            onChange={(e) => setNewFirstName(e.target.value)}
            placeholder="First name"
            className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <button
            type="submit"
            disabled={creating}
            className="inline-flex items-center justify-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {creating && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            <span>Create Staff</span>
          </button>
        </div>
      </form>

      {/* Grant Scope Modal */}
      {grantTargetUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form
            onSubmit={handleGrantScope}
            className="w-full max-w-lg space-y-4 rounded-xl bg-white p-5 shadow-2xl"
          >
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <Shield className="h-4 w-4 text-blue-600" />
              <span>Grant Scoped Role to {grantTargetUser.email}</span>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700">Role</label>
                <select
                  value={grantRoleSlug}
                  onChange={(e) => setGrantRoleSlug(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  {roles.map((r) => (
                    <option key={r.slug} value={r.slug}>
                      {r.name} ({r.slug})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-medium text-slate-700">
                  Curriculum Scope (blank = Global scope)
                </label>
                <select
                  value={grantNodeId}
                  onChange={(e) => setGrantNodeId(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
                >
                  <option value="">Global (all curriculum nodes)</option>
                  {taxonomyNodes.map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block font-medium text-slate-700">
                  Optional Expiration (leave blank for non-expiring)
                </label>
                <input
                  type="datetime-local"
                  value={grantExpiresAt}
                  onChange={(e) => setGrantExpiresAt(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5"
                />
              </div>

              <label className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={grantSelfPublish}
                  onChange={(e) => setGrantSelfPublish(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600"
                />
                <span>Allow self-publish (`can_self_publish` — overrides separation of duties)</span>
              </label>

              <div>
                <label className="block font-medium text-slate-700">Notes (optional)</label>
                <input
                  type="text"
                  value={grantNotes}
                  onChange={(e) => setGrantNotes(e.target.value)}
                  placeholder="e.g. Class 10 Science verification lead"
                  className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setGrantTargetUser(null)}
                className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={granting}
                className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
              >
                {granting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>Grant Scope</span>
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Staff Users Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        {loading ? (
          <div className="p-8 text-center text-xs text-slate-500">Loading staff accounts...</div>
        ) : (
          <div className="divide-y divide-slate-100">
            {users.map((u) => (
              <div key={u.id} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{u.email}</span>
                      <span className="text-xs text-slate-500">(@{u.username})</span>
                      {u.is_super_admin && (
                        <span className="rounded-full bg-purple-100 px-2 py-0.5 text-[10px] font-semibold text-purple-800">
                          Super Admin
                        </span>
                      )}
                      {u.is_active ? (
                        <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
                          <CheckCircle2 className="h-3 w-3" /> Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-0.5 rounded-full bg-red-50 px-2 py-0.5 text-[10px] font-medium text-red-700">
                          <XCircle className="h-3 w-3" /> Inactive
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setGrantTargetUser(u)}
                      className="rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100"
                    >
                      + Assign Scope
                    </button>
                    <button
                      type="button"
                      onClick={() => handleToggleActive(u)}
                      className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {u.is_active ? "Deactivate" : "Reactivate"}
                    </button>
                  </div>
                </div>

                <div className="mt-2.5 flex flex-wrap gap-2">
                  {u.assignments.length === 0 ? (
                    <span className="text-[11px] italic text-slate-400">
                      No scope assignments (0 access)
                    </span>
                  ) : (
                    u.assignments.map((a) => (
                      <div
                        key={a.id}
                        className={`inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-[11px] ${
                          a.is_active
                            ? "border-slate-200 bg-slate-50 text-slate-800"
                            : "border-slate-100 bg-slate-50/50 text-slate-400 line-through"
                        }`}
                      >
                        <span className="font-semibold">{a.role_name}</span>
                        <span>· {a.taxonomy_node_name || a.taxonomy_node_code || "Global"}</span>
                        {a.can_self_publish && (
                          <span className="rounded bg-amber-100 px-1 text-[10px] text-amber-800">
                            self-publish
                          </span>
                        )}
                        {a.expires_at && (
                          <span className="text-[10px] text-slate-500">
                            exp {new Date(a.expires_at).toLocaleDateString()}
                          </span>
                        )}
                        {a.is_active && (
                          <button
                            type="button"
                            onClick={() => handleRevoke(a)}
                            className="inline-flex items-center gap-0.5 rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-semibold text-red-700 hover:bg-red-100"
                            title="Revoke immediately"
                          >
                            <Ban className="h-3 w-3" />
                            <span>Revoke</span>
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
