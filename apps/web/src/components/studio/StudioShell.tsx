"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BookOpen,
  FileUp,
  LogOut,
  ShieldCheck,
  ScrollText,
  UserCheck,
  Loader2,
} from "lucide-react";
import { studioFetch, StudioApiError } from "@/lib/api";
import type { StudioMeOut } from "@/lib/types";

interface StudioAuthContextValue {
  me: StudioMeOut | null;
  loading: boolean;
  refreshMe: () => Promise<void>;
  hasCapability: (cap: string) => boolean;
}

const StudioAuthContext = createContext<StudioAuthContextValue>({
  me: null,
  loading: true,
  refreshMe: async () => {},
  hasCapability: () => false,
});

export function useStudioAuth() {
  return useContext(StudioAuthContext);
}

export function StudioShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [me, setMe] = useState<StudioMeOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [signingOut, setSigningOut] = useState(false);

  const isLoginRoute = pathname === "/studio/login";

  const refreshMe = useCallback(async () => {
    try {
      const profile = await studioFetch<StudioMeOut>("/api/studio/auth/me");
      setMe(profile);
    } catch (err) {
      setMe(null);
      if (!isLoginRoute) {
        if (err instanceof StudioApiError && (err.status === 401 || err.status === 403)) {
          router.replace(`/studio/login?next=${encodeURIComponent(pathname || "/studio")}`);
        } else {
          router.replace("/studio/login");
        }
      }
    } finally {
      setLoading(false);
    }
  }, [isLoginRoute, pathname, router]);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const handleLogout = async () => {
    setSigningOut(true);
    try {
      await studioFetch("/api/studio/auth/logout", { method: "POST" });
    } catch {
      // ignore network error on logout
    } finally {
      setMe(null);
      setSigningOut(false);
      router.replace("/studio/login");
    }
  };

  const hasCapability = useCallback(
    (cap: string) => {
      if (!me) return false;
      if (me.is_super_admin) return true;
      return me.capabilities.includes(cap);
    },
    [me]
  );

  if (isLoginRoute) {
    return (
      <StudioAuthContext.Provider value={{ me, loading, refreshMe, hasCapability }}>
        {children}
      </StudioAuthContext.Provider>
    );
  }

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex items-center gap-3 text-slate-600">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
          <span className="text-sm font-medium">Loading Verification Studio...</span>
        </div>
      </div>
    );
  }

  if (!me) {
    return null;
  }

  const navItems = [
    { href: "/studio", label: "Books", icon: BookOpen, show: true },
    { href: "/studio/import", label: "Import Book", icon: FileUp, show: hasCapability("v1.import") },
    { href: "/studio/admin/users", label: "Users & Roles", icon: UserCheck, show: me.is_super_admin },
    { href: "/studio/admin/audit", label: "Audit Log", icon: ScrollText, show: me.is_super_admin },
  ].filter((item) => item.show);

  return (
    <StudioAuthContext.Provider value={{ me, loading, refreshMe, hasCapability }}>
      <div className="flex min-h-screen flex-col bg-slate-50">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white">
          <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between px-4 sm:px-6">
            <div className="flex items-center gap-6">
              <Link href="/studio" className="flex items-center gap-2 font-semibold text-slate-900">
                <ShieldCheck className="h-5 w-5 text-blue-600" />
                <span>MOC Study Studio</span>
              </Link>
              <nav className="flex items-center gap-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active =
                    item.href === "/studio"
                      ? pathname === "/studio" || pathname.startsWith("/studio/books/")
                      : pathname.startsWith(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                        active
                          ? "bg-blue-50 text-blue-700"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            </div>

            <div className="flex items-center gap-3">
              <div className="hidden text-right sm:block">
                <div className="text-xs font-semibold text-slate-800">{me.email}</div>
                <div className="text-[11px] text-slate-500">
                  {me.is_super_admin
                    ? "Super Admin"
                    : me.assignments.length > 0
                    ? me.assignments
                        .map((a) => `${a.role_name}${a.taxonomy_node_name ? ` (${a.taxonomy_node_name})` : " (Global)"}`)
                        .slice(0, 2)
                        .join(" · ")
                    : "No Active Scopes"}
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                disabled={signingOut}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span>Sign Out</span>
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-5 sm:px-6">{children}</main>
      </div>
    </StudioAuthContext.Provider>
  );
}
