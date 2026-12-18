"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { FileUp, CheckCircle2, AlertTriangle, Loader2, ArrowRight } from "lucide-react";
import { studioFetch, StudioApiError } from "@/lib/api";
import { useStudioAuth } from "@/components/studio/StudioShell";
import type { ImportJobOut, TaxonomyNodeOut } from "@/lib/types";

function flattenTaxonomy(nodes: TaxonomyNodeOut[], depth = 0): Array<{ code: string; label: string }> {
  const result: Array<{ code: string; label: string }> = [];
  for (const node of nodes) {
    result.push({
      code: node.code,
      label: `${"— ".repeat(depth)}${node.name_en || node.name} (${node.code})`,
    });
    if (node.children && node.children.length > 0) {
      result.push(...flattenTaxonomy(node.children, depth + 1));
    }
  }
  return result;
}

export default function StudioImportPage() {
  const { hasCapability } = useStudioAuth();
  const [file, setFile] = useState<File | null>(null);
  const [bookTitle, setBookTitle] = useState("");
  const [bookSlug, setBookSlug] = useState("");
  const [primaryLang, setPrimaryLang] = useState("eng");
  const [license, setLicense] = useState("ncert_oer");
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [taxonomyOptions, setTaxonomyOptions] = useState<Array<{ code: string; label: string }>>([]);
  const [force, setForce] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [job, setJob] = useState<ImportJobOut | null>(null);

  useEffect(() => {
    const loadTaxonomy = async () => {
      try {
        const res = await studioFetch<{ items?: TaxonomyNodeOut[] } | TaxonomyNodeOut[]>("/api/v1/taxonomy/tree");
        const nodes = Array.isArray(res) ? res : res.items || [];
        setTaxonomyOptions(flattenTaxonomy(nodes));
      } catch {
        // non-blocking
      }
    };
    void loadTaxonomy();
  }, []);

  if (!hasCapability("v1.import")) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-sm text-red-800">
        You do not have permission to import books. Contact the Super Admin to request Ingestion Operator access.
      </div>
    );
  }

  const toggleCode = (code: string) => {
    setSelectedCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a structured Markdown (.md), JSON (.json), or ZIP (.zip) bundle.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setJob(null);

    try {
      const formData = new FormData();
      formData.append("file", file);
      if (bookTitle.trim()) formData.append("book_title", bookTitle.trim());
      if (bookSlug.trim()) formData.append("book_slug", bookSlug.trim());
      formData.append("primary_lang", primaryLang);
      formData.append("license", license);
      if (selectedCodes.length > 0) {
        formData.append("taxonomy_codes", selectedCodes.join(","));
      }
      formData.append("force", force ? "true" : "false");
      formData.append("sync", "true");

      const created = await studioFetch<ImportJobOut>("/api/studio/imports", {
        method: "POST",
        body: formData,
      });
      setJob(created);
    } catch (err) {
      if (err instanceof StudioApiError) {
        setError(err.detail);
      } else {
        setError(err instanceof Error ? err.message : "Import failed");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Import Structured Book</h1>
        <p className="text-xs text-slate-500">
          Upload a structured Markdown (<code>.md</code>), JSON (<code>.json</code>), or content bundle (<code>.zip</code>). Newly imported books always start as <strong>Internal Only</strong> until Super Admin publishes them.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}

      {job && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <span>
                Import {job.status}: {job.book_slug} ({job.progress_items}/{job.total_items} items)
              </span>
            </div>
            <Link
              href={`/studio/books/${job.book_id}`}
              className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
            >
              <span>Open Verification Workspace</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {job.warnings_count > 0 && (
            <div className="mt-2 flex items-center gap-1.5 text-amber-800">
              <AlertTriangle className="h-3.5 w-3.5" />
              <span>{job.warnings_count} warning(s) reported during import.</span>
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Structured Content File (.md, .json, .zip)
          </label>
          <div className="mt-1.5 flex items-center justify-center rounded-lg border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-6">
            <label className="flex cursor-pointer flex-col items-center text-center">
              <FileUp className="mb-1.5 h-6 w-6 text-blue-600" />
              <span className="text-xs font-medium text-slate-700">
                {file ? file.name : "Click to choose a Markdown, JSON, or ZIP bundle"}
              </span>
              <span className="mt-0.5 text-[11px] text-slate-400">
                Raw PDF OCR is not supported here — upload pre-converted structured bundles.
              </span>
              <input
                type="file"
                accept=".md,.markdown,.json,.zip"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="hidden"
              />
            </label>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Book Title (optional override)</label>
            <input
              type="text"
              value={bookTitle}
              onChange={(e) => setBookTitle(e.target.value)}
              placeholder="NCERT Class 10 Science"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Book Slug (optional override)</label>
            <input
              type="text"
              value={bookSlug}
              onChange={(e) => setBookSlug(e.target.value)}
              placeholder="ncert-class-10-science"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Primary Language</label>
            <select
              value={primaryLang}
              onChange={(e) => setPrimaryLang(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs"
            >
              <option value="eng">English (eng)</option>
              <option value="hin">Hindi / Devanagari (hin)</option>
              <option value="hin+eng">Bilingual Hindi + English (hin+eng)</option>
              <option value="san">Sanskrit (san)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">Content License</label>
            <select
              value={license}
              onChange={(e) => setLicense(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs"
            >
              <option value="ncert_oer">NCERT OER</option>
              <option value="public_domain">Public Domain</option>
              <option value="cc_by">CC BY</option>
              <option value="cc_by_sa">CC BY-SA</option>
              <option value="own_original">Own Original</option>
              <option value="copyrighted_internal">Copyrighted (Internal Only)</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-700">
            Curriculum Taxonomy Nodes (select scopes matching your assignment)
          </label>
          <div className="mt-1.5 max-h-40 overflow-y-auto rounded-md border border-slate-200 bg-slate-50 p-2">
            {taxonomyOptions.length === 0 ? (
              <div className="text-[11px] text-slate-400">No taxonomy nodes loaded.</div>
            ) : (
              <div className="space-y-1">
                {taxonomyOptions.map((opt) => (
                  <label
                    key={opt.code}
                    className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-0.5 text-xs hover:bg-white"
                  >
                    <input
                      type="checkbox"
                      checked={selectedCodes.includes(opt.code)}
                      onChange={() => toggleCode(opt.code)}
                      className="rounded border-slate-300 text-blue-600"
                    />
                    <span className="text-slate-700">{opt.label}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
        </div>

        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={force}
            onChange={(e) => setForce(e.target.checked)}
            className="rounded border-slate-300 text-blue-600"
          />
          <span>Force re-import even if source checksum matches an earlier import</span>
        </label>

        <div className="flex justify-end pt-2">
          <button
            type="submit"
            disabled={submitting || !file}
            className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            <span>Upload & Import Book</span>
          </button>
        </div>
      </form>
    </div>
  );
}
