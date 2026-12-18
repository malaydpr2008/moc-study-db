"use client";

import React, { useState, useEffect } from "react";
import { Sparkles, Save, Loader2, Tag } from "lucide-react";
import type { TopicChunkOut } from "@/lib/types";

interface MetadataDrawerProps {
  chunk: TopicChunkOut;
  canEdit: boolean;
  canEnrich: boolean;
  onSaveMetadata: (payload: {
    keywords: string[];
    concepts: string[];
    summary_en: string;
    summary_hi: string;
    syllabus_codes: string[];
    search_aliases: string[];
    difficulty: string;
    tag_slugs: string[];
    expected_version: number;
    reason: string;
  }) => Promise<void>;
  onAutoEnrich: (force: boolean) => Promise<void>;
}

function splitCsv(val: string): string[] {
  return val
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function MetadataDrawer({
  chunk,
  canEdit,
  canEnrich,
  onSaveMetadata,
  onAutoEnrich,
}: MetadataDrawerProps) {
  const meta = chunk.metadata || {};
  const [keywords, setKeywords] = useState("");
  const [concepts, setConcepts] = useState("");
  const [aliases, setAliases] = useState("");
  const [syllabusCodes, setSyllabusCodes] = useState("");
  const [tagSlugs, setTagSlugs] = useState("");
  const [summaryEn, setSummaryEn] = useState("");
  const [summaryHi, setSummaryHi] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [saving, setSaving] = useState(false);
  const [enriching, setEnriching] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const m = chunk.metadata || {};
    setKeywords(Array.isArray(m.keywords) ? (m.keywords as string[]).join(", ") : "");
    setConcepts(Array.isArray(m.concepts) ? (m.concepts as string[]).join(", ") : "");
    setSyllabusCodes(
      Array.isArray(m.syllabus_codes) ? (m.syllabus_codes as string[]).join(", ") : ""
    );
    setSummaryEn(typeof m.summary_en === "string" ? m.summary_en : "");
    setSummaryHi(typeof m.summary_hi === "string" ? m.summary_hi : "");
    setAliases((chunk.search_aliases || []).join(", "));
    setTagSlugs((chunk.tag_slugs || []).join(", "));
    setDifficulty(chunk.difficulty || "");
    setMessage(null);
  }, [chunk]);

  const manualOverrides = Array.isArray(meta._manual_overrides)
    ? (meta._manual_overrides as string[])
    : [];

  const handleSave = async () => {
    setSaving(true);
    setMessage(null);
    try {
      await onSaveMetadata({
        keywords: splitCsv(keywords),
        concepts: splitCsv(concepts),
        summary_en: summaryEn.trim(),
        summary_hi: summaryHi.trim(),
        syllabus_codes: splitCsv(syllabusCodes),
        search_aliases: splitCsv(aliases),
        difficulty,
        tag_slugs: splitCsv(tagSlugs),
        expected_version: chunk.version,
        reason: "Edited metadata in Verification Studio",
      });
      setMessage("Metadata saved (manual overrides protected).");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Failed to save metadata");
    } finally {
      setSaving(false);
    }
  };

  const handleEnrich = async (force: boolean) => {
    setEnriching(true);
    setMessage(null);
    try {
      await onAutoEnrich(force);
      setMessage(
        force
          ? "Auto-enrichment completed (manual overrides refreshed)."
          : "Auto-enrichment completed (manual overrides preserved)."
      );
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Auto-enrichment failed");
    } finally {
      setEnriching(false);
    }
  };

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
        <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
          <Tag className="h-4 w-4 text-blue-600" />
          <span>Structured Metadata</span>
        </div>
        {canEnrich && (
          <button
            type="button"
            disabled={enriching}
            onClick={() => handleEnrich(false)}
            className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
            title="Auto-extract keywords, Hinglish aliases & concepts while preserving manual edits"
          >
            {enriching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            <span>Auto-Enrich</span>
          </button>
        )}
      </div>

      {manualOverrides.length > 0 && (
        <div className="rounded bg-blue-50 px-2.5 py-1.5 text-[11px] text-blue-800">
          Manual overrides protected: <span className="font-medium">{manualOverrides.join(", ")}</span>
        </div>
      )}

      {message && (
        <div className="rounded bg-slate-100 px-2.5 py-1.5 text-xs text-slate-700">{message}</div>
      )}

      <div className="space-y-2.5 text-xs">
        <div>
          <label className="block font-medium text-slate-700">Keywords (comma-separated)</label>
          <input
            type="text"
            value={keywords}
            disabled={!canEdit}
            onChange={(e) => setKeywords(e.target.value)}
            placeholder="quadratic, roots, factorisation"
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
          />
        </div>

        <div>
          <label className="block font-medium text-slate-700">Hinglish Search Aliases (comma-separated)</label>
          <input
            type="text"
            value={aliases}
            disabled={!canEdit}
            onChange={(e) => setAliases(e.target.value)}
            placeholder="dvighat samikaran, prakash paravartan"
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
          />
        </div>

        <div>
          <label className="block font-medium text-slate-700">Concepts (comma-separated)</label>
          <input
            type="text"
            value={concepts}
            disabled={!canEdit}
            onChange={(e) => setConcepts(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block font-medium text-slate-700">Difficulty</label>
            <select
              value={difficulty}
              disabled={!canEdit}
              onChange={(e) => setDifficulty(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 disabled:bg-slate-50"
            >
              <option value="">Unspecified</option>
              <option value="beginner">Beginner</option>
              <option value="intermediate">Intermediate</option>
              <option value="advanced">Advanced</option>
            </select>
          </div>
          <div>
            <label className="block font-medium text-slate-700">Tags (slugs)</label>
            <input
              type="text"
              value={tagSlugs}
              disabled={!canEdit}
              onChange={(e) => setTagSlugs(e.target.value)}
              placeholder="ncert, board-exam"
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
            />
          </div>
        </div>

        <div>
          <label className="block font-medium text-slate-700">Syllabus Codes (comma-separated)</label>
          <input
            type="text"
            value={syllabusCodes}
            disabled={!canEdit}
            onChange={(e) => setSyllabusCodes(e.target.value)}
            placeholder="cbse-10-math-ch04"
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
          />
        </div>

        <div>
          <label className="block font-medium text-slate-700">Summary (English)</label>
          <textarea
            rows={2}
            value={summaryEn}
            disabled={!canEdit}
            onChange={(e) => setSummaryEn(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
          />
        </div>

        <div>
          <label className="block font-medium text-slate-700">Summary (Hindi / हिन्दी)</label>
          <textarea
            rows={2}
            value={summaryHi}
            disabled={!canEdit}
            onChange={(e) => setSummaryHi(e.target.value)}
            className="devanagari-text mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 disabled:bg-slate-50"
          />
        </div>
      </div>

      {canEdit && (
        <div className="flex items-center justify-end pt-2">
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
            <span>Save Metadata</span>
          </button>
        </div>
      )}
    </div>
  );
}
