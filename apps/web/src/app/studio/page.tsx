"use client";

import React, { useEffect, useState, useMemo } from "react";
import Link from "next/link";
import { BookOpen, FileUp, Search, Lock, Globe, CheckCircle2, AlertCircle } from "lucide-react";
import { studioFetch } from "@/lib/api";
import { useStudioAuth } from "@/components/studio/StudioShell";
import type { SourceBookOut } from "@/lib/types";

export default function StudioBooksPage() {
  const { me, hasCapability } = useStudioAuth();
  const [books, setBooks] = useState<SourceBookOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [visFilter, setVisFilter] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const params = new URLSearchParams();
        if (statusFilter) params.set("status", statusFilter);
        if (visFilter) params.set("visibility", visFilter);
        const url = `/api/studio/books${params.toString() ? `?${params.toString()}` : ""}`;
        const data = await studioFetch<SourceBookOut[]>(url);
        if (active) setBooks(data);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load books");
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [statusFilter, visFilter]);

  const filteredBooks = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return books;
    return books.filter(
      (b) =>
        b.title.toLowerCase().includes(q) ||
        b.slug.toLowerCase().includes(q) ||
        b.taxonomy_codes.some((c) => c.toLowerCase().includes(q))
    );
  }, [books, query]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">V1 Source Library</h1>
          <p className="text-xs text-slate-500">
            Showing books within your assigned curriculum scopes.
          </p>
        </div>

        {hasCapability("v1.import") && (
          <Link
            href="/studio/import"
            className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <FileUp className="h-4 w-4" />
            <span>Import Structured Book</span>
          </Link>
        )}
      </div>

      {me && !me.is_super_admin && me.assignments.length === 0 && (
        <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <div className="font-semibold">No active curriculum scopes assigned</div>
            <p className="mt-0.5 text-amber-800">
              Your account currently has zero scope assignments (least privilege by default). Ask the Super Admin to assign a role and subject scope.
            </p>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter books by title, slug, or taxonomy code..."
            className="w-full rounded-md border border-slate-300 py-1.5 pl-8 pr-3 text-xs focus:border-blue-500 focus:outline-none"
          />
        </div>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="imported">Imported</option>
          <option value="in_review">In Review</option>
          <option value="verified">Verified</option>
          <option value="archived">Archived</option>
        </select>

        <select
          value={visFilter}
          onChange={(e) => setVisFilter(e.target.value)}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
        >
          <option value="">All Visibility</option>
          <option value="internal_only">Internal Only</option>
          <option value="public_open">Public Open</option>
        </select>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
          Loading books...
        </div>
      ) : filteredBooks.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center">
          <BookOpen className="mx-auto mb-2 h-7 w-7 text-slate-400" />
          <div className="text-sm font-medium text-slate-700">No books found in your scope</div>
          <p className="mt-1 text-xs text-slate-500">
            Import a structured Markdown, JSON, or ZIP book bundle to begin verification.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filteredBooks.map((book) => {
            const totalChunks = book.chunk_count || 0;
            const verifiedChunks = book.verified_chunk_count || 0;
            const pct = totalChunks > 0 ? Math.round((verifiedChunks / totalChunks) * 100) : 0;

            return (
              <Link
                key={book.id}
                href={`/studio/books/${book.id}`}
                className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-xs transition hover:border-blue-300 hover:shadow-sm"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="devanagari-text text-sm font-semibold text-slate-900 group-hover:text-blue-700">
                      {book.title}
                    </h2>
                    <span
                      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        book.visibility === "public_open"
                          ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                          : "bg-slate-100 text-slate-700 ring-1 ring-slate-200"
                      }`}
                    >
                      {book.visibility === "public_open" ? (
                        <Globe className="h-3 w-3" />
                      ) : (
                        <Lock className="h-3 w-3" />
                      )}
                      {book.visibility === "public_open" ? "Public" : "Internal"}
                    </span>
                  </div>

                  <div className="mt-1 text-[11px] text-slate-500">
                    {book.slug} · {book.primary_lang} · {book.license}
                  </div>

                  {book.taxonomy_codes.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {book.taxonomy_codes.map((code) => (
                        <span
                          key={code}
                          className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-700"
                        >
                          {code}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="mt-4 border-t border-slate-100 pt-3">
                  <div className="flex items-center justify-between text-[11px] text-slate-600">
                    <span className="inline-flex items-center gap-1 font-medium capitalize">
                      {book.status === "verified" && (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      )}
                      {book.status.replace("_", " ")}
                    </span>
                    <span>
                      {verifiedChunks}/{totalChunks} topics verified ({pct}%)
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-emerald-500 transition-all"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
