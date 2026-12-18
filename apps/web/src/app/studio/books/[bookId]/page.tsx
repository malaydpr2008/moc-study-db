"use client";

import React, { useEffect, useState, useCallback, useMemo } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  Flag,
  Save,
  Scissors,
  Merge,
  History,
  Tag,
  Image as ImageIcon,
  Globe,
  Lock,
  Loader2,
  AlertTriangle,
} from "lucide-react";
import { studioFetch, StudioApiError } from "@/lib/api";
import { useStudioAuth } from "@/components/studio/StudioShell";
import { MarkdownMathPreview } from "@/components/studio/MarkdownMathPreview";
import { ReferencePageViewer } from "@/components/studio/ReferencePageViewer";
import { ChunkSplitModal } from "@/components/studio/ChunkSplitModal";
import { MetadataDrawer } from "@/components/studio/MetadataDrawer";
import { RevisionHistoryDrawer } from "@/components/studio/RevisionHistoryDrawer";
import type {
  BookChapterOut,
  BookPageOut,
  ChunkMergeOut,
  ChunkSplitOut,
  RevisionOut,
  SourceBookDetailOut,
  SourceBookOut,
  TopicChunkOut,
} from "@/lib/types";

type RightPanelTab = "none" | "pages" | "metadata" | "revisions";

export default function BookVerificationWorkspacePage() {
  const params = useParams<{ bookId: string }>();
  const bookId = params.bookId;
  const { me, hasCapability } = useStudioAuth();

  const [book, setBook] = useState<SourceBookDetailOut | null>(null);
  const [chapters, setChapters] = useState<BookChapterOut[]>([]);
  const [chunks, setChunks] = useState<TopicChunkOut[]>([]);
  const [selectedChunkId, setSelectedChunkId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Editor state
  const [titleEn, setTitleEn] = useState("");
  const [titleHi, setTitleHi] = useState("");
  const [bodyMarkdown, setBodyMarkdown] = useState("");
  const [editReason, setEditReason] = useState("");
  const [saving, setSaving] = useState(false);

  // Panels & modals
  const [rightPanel, setRightPanel] = useState<RightPanelTab>("none");
  const [pages, setPages] = useState<BookPageOut[]>([]);
  const [pagesLoading, setPagesLoading] = useState(false);
  const [revisions, setRevisions] = useState<RevisionOut[]>([]);
  const [revisionsLoading, setRevisionsLoading] = useState(false);
  const [showSplitModal, setShowSplitModal] = useState(false);

  const canEdit = hasCapability("v1.edit");
  const canVerify = hasCapability("v1.verify");
  const canSplitMerge = hasCapability("v1.split_merge");
  const canEnrich = hasCapability("v1.enrich");
  const canRollback = hasCapability("v1.rollback");
  const canFlag = hasCapability("v1.flag");
  const isSuperAdmin = Boolean(me?.is_super_admin);

  const loadWorkspace = useCallback(
    async (preserveChunkId?: string | null) => {
      setLoading(true);
      setError(null);
      try {
        const [bookData, chaptersData, chunksData] = await Promise.all([
          studioFetch<SourceBookDetailOut>(`/api/studio/books/${bookId}`),
          studioFetch<BookChapterOut[]>(`/api/studio/books/${bookId}/chapters`),
          studioFetch<TopicChunkOut[]>(`/api/studio/books/${bookId}/chunks`),
        ]);
        setBook(bookData);
        setChapters(chaptersData);
        setChunks(chunksData);
        const targetId =
          preserveChunkId && chunksData.some((c) => c.id === preserveChunkId)
            ? preserveChunkId
            : chunksData[0]?.id || null;
        setSelectedChunkId(targetId);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load verification workspace");
      } finally {
        setLoading(false);
      }
    },
    [bookId]
  );

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const selectedChunk = useMemo(
    () => chunks.find((c) => c.id === selectedChunkId) || null,
    [chunks, selectedChunkId]
  );

  useEffect(() => {
    if (!selectedChunk) return;
    setTitleEn(selectedChunk.title_en || "");
    setTitleHi(selectedChunk.title_hi || "");
    setBodyMarkdown(selectedChunk.body_markdown || "");
    setEditReason("");
  }, [selectedChunk]);

  const nextSiblingChunk = useMemo(() => {
    if (!selectedChunk) return null;
    const sameChapter = chunks
      .filter((c) => c.chapter_id === selectedChunk.chapter_id && c.status !== "archived")
      .sort((a, b) => a.sort_order - b.sort_order);
    const idx = sameChapter.findIndex((c) => c.id === selectedChunk.id);
    if (idx === -1 || idx + 1 >= sameChapter.length) return null;
    return sameChapter[idx + 1];
  }, [chunks, selectedChunk]);

  const loadPagesForChunk = useCallback(
    async (chunk: TopicChunkOut) => {
      setPagesLoading(true);
      try {
        const qs = new URLSearchParams();
        if (chunk.page_start != null) qs.set("page_start", String(chunk.page_start));
        if (chunk.page_end != null) qs.set("page_end", String(chunk.page_end));
        const data = await studioFetch<BookPageOut[]>(
          `/api/studio/books/${bookId}/pages${qs.toString() ? `?${qs.toString()}` : ""}`
        );
        setPages(data);
      } catch {
        setPages([]);
      } finally {
        setPagesLoading(false);
      }
    },
    [bookId]
  );

  const loadRevisionsForChunk = useCallback(async (chunkId: string) => {
    setRevisionsLoading(true);
    try {
      const data = await studioFetch<RevisionOut[]>(`/api/studio/chunks/${chunkId}/revisions`);
      setRevisions(data);
    } catch {
      setRevisions([]);
    } finally {
      setRevisionsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!selectedChunk) return;
    if (rightPanel === "pages") {
      void loadPagesForChunk(selectedChunk);
    } else if (rightPanel === "revisions") {
      void loadRevisionsForChunk(selectedChunk.id);
    }
  }, [rightPanel, selectedChunk, loadPagesForChunk, loadRevisionsForChunk]);

  const updateChunkInList = (updated: TopicChunkOut) => {
    setChunks((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
  };

  const handleSaveChunk = async () => {
    if (!selectedChunk) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await studioFetch<TopicChunkOut>(`/api/studio/chunks/${selectedChunk.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title_en: titleEn,
          title_hi: titleHi,
          body_markdown: bodyMarkdown,
          expected_version: selectedChunk.version,
          reason: editReason.trim() || "Saved in Verification Workspace",
        }),
      });
      updateChunkInList(updated);
      setNotice(`Saved v${updated.version}.`);
      if (rightPanel === "revisions") void loadRevisionsForChunk(updated.id);
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const handleVerifyChunk = async () => {
    if (!selectedChunk) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const verified = await studioFetch<TopicChunkOut>(
        `/api/studio/chunks/${selectedChunk.id}/verify`,
        {
          method: "POST",
          body: JSON.stringify({ sync_index: true, reason: "Verified in Studio" }),
        }
      );
      updateChunkInList(verified);
      setNotice("Topic marked verified and indexed.");
      if (rightPanel === "revisions") void loadRevisionsForChunk(verified.id);
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Verification failed");
    } finally {
      setSaving(false);
    }
  };

  const handleFlagChunk = async () => {
    if (!selectedChunk) return;
    const reason = window.prompt("Enter reason for flagging this topic as Needs Review:");
    if (!reason || !reason.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const flagged = await studioFetch<TopicChunkOut>(
        `/api/studio/chunks/${selectedChunk.id}/flag`,
        {
          method: "POST",
          body: JSON.stringify({ reason: reason.trim() }),
        }
      );
      updateChunkInList(flagged);
      setNotice("Topic flagged as Needs Review.");
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Flagging failed");
    } finally {
      setSaving(false);
    }
  };

  const handleMergeWithNext = async () => {
    if (!selectedChunk || !nextSiblingChunk) return;
    const confirmed = window.confirm(
      `Merge "${nextSiblingChunk.title_en || nextSiblingChunk.title_hi || nextSiblingChunk.slug}" into "${selectedChunk.title_en || selectedChunk.title_hi || selectedChunk.slug}"? The merged second chunk will be soft-archived.`
    );
    if (!confirmed) return;
    setSaving(true);
    setError(null);
    try {
      const res = await studioFetch<ChunkMergeOut>(
        `/api/studio/chunks/${selectedChunk.id}/merge`,
        {
          method: "POST",
          body: JSON.stringify({
            source_chunk_id: nextSiblingChunk.id,
            expected_version: selectedChunk.version,
            reason: "Merged adjacent topic in Verification Workspace",
          }),
        }
      );
      setNotice("Merged chunks cleanly (absorbed chunk soft-archived).");
      await loadWorkspace(res.merged_chunk.id);
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Merge failed");
    } finally {
      setSaving(false);
    }
  };

  const handleVerifyBook = async () => {
    if (!book) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await studioFetch<SourceBookOut>(`/api/studio/books/${book.id}/verify`, {
        method: "POST",
        body: JSON.stringify({ status: "verified", reason: "Book verified in Studio" }),
      });
      setBook((prev) => (prev ? { ...prev, status: updated.status } : prev));
      setNotice("Book marked Verified.");
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Book verification failed");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleVisibility = async () => {
    if (!book || !isSuperAdmin) return;
    const targetVis = book.visibility === "public_open" ? "internal_only" : "public_open";
    const confirmed = window.confirm(
      `Change book visibility from ${book.visibility} to ${targetVis}? This action is recorded in the Audit Log.`
    );
    if (!confirmed) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await studioFetch<SourceBookOut>(
        `/api/studio/books/${book.id}/visibility`,
        {
          method: "POST",
          body: JSON.stringify({
            visibility: targetVis,
            reason: "Super Admin toggled visibility in Studio",
          }),
        }
      );
      setBook((prev) => (prev ? { ...prev, visibility: updated.visibility } : prev));
      setNotice(`Book visibility updated to ${updated.visibility}.`);
    } catch (err) {
      setError(err instanceof StudioApiError ? err.detail : "Visibility update failed");
    } finally {
      setSaving(false);
    }
  };

  const filteredChunks = useMemo(() => {
    if (!statusFilter) return chunks;
    return chunks.filter((c) => c.status === statusFilter);
  }, [chunks, statusFilter]);

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center text-xs text-slate-500">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-blue-600" />
        Loading Verification Workspace...
      </div>
    );
  }

  if (!book) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-xs text-red-800">
        {error || "Book not found or outside your assigned scope."}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Book Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3">
        <div className="flex items-center gap-3">
          <Link
            href="/studio"
            className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="devanagari-text text-base font-bold text-slate-900">{book.title}</h1>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold capitalize text-slate-700">
                {book.status.replace("_", " ")}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                  book.visibility === "public_open"
                    ? "bg-emerald-50 text-emerald-700"
                    : "bg-amber-50 text-amber-800"
                }`}
              >
                {book.visibility === "public_open" ? (
                  <Globe className="h-3 w-3" />
                ) : (
                  <Lock className="h-3 w-3" />
                )}
                {book.visibility === "public_open" ? "Public Open" : "Internal Only"}
              </span>
            </div>
            <div className="text-[11px] text-slate-500">
              {book.slug} · {book.license} · {chapters.length} chapters · {chunks.length} active topics
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canVerify && book.status !== "verified" && (
            <button
              type="button"
              disabled={saving}
              onClick={handleVerifyBook}
              className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Mark Book Verified</span>
            </button>
          )}
          {isSuperAdmin && (
            <button
              type="button"
              disabled={saving}
              onClick={handleToggleVisibility}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              {book.visibility === "public_open" ? (
                <>
                  <Lock className="h-3.5 w-3.5" />
                  <span>Set Internal Only</span>
                </>
              ) : (
                <>
                  <Globe className="h-3.5 w-3.5" />
                  <span>Publish to Public V1</span>
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-md border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      {/* Main 3-column Workspace */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Sidebar: Chapters & Topic Chunks */}
        <aside className="rounded-xl border border-slate-200 bg-white p-3 lg:col-span-3">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-800">Chapters & Topics</span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded border border-slate-300 bg-white px-1.5 py-1 text-[11px]"
            >
              <option value="">All</option>
              <option value="draft">Draft</option>
              <option value="needs_review">Needs Review</option>
              <option value="verified">Verified</option>
            </select>
          </div>

          <div className="max-h-[70vh] space-y-3 overflow-y-auto pr-1">
            {chapters.length > 0 ? (
              chapters.map((ch) => {
                const chChunks = filteredChunks
                  .filter((c) => c.chapter_id === ch.id)
                  .sort((a, b) => a.sort_order - b.sort_order);
                return (
                  <div key={ch.id}>
                    <div className="devanagari-text mb-1 px-1.5 text-[11px] font-bold uppercase tracking-wide text-slate-500">
                      {ch.chapter_number ? `Ch ${ch.chapter_number}: ` : ""}
                      {ch.title_en || ch.title_hi || ch.slug}
                    </div>
                    <div className="space-y-1">
                      {chChunks.map((c) => (
                        <button
                          key={c.id}
                          type="button"
                          onClick={() => setSelectedChunkId(c.id)}
                          className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2 text-left text-xs transition ${
                            c.id === selectedChunkId
                              ? "bg-blue-50 font-semibold text-blue-800 ring-1 ring-blue-200"
                              : "text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          <span className="devanagari-text truncate">
                            {c.title_en || c.title_hi || c.slug}
                          </span>
                          <span
                            className={`shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                              c.status === "verified"
                                ? "bg-emerald-100 text-emerald-700"
                                : c.status === "needs_review"
                                ? "bg-amber-100 text-amber-800"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {c.status === "verified"
                              ? "Verified"
                              : c.status === "needs_review"
                              ? "Review"
                              : "Draft"}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })
            ) : (
              <div className="space-y-1">
                {filteredChunks.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setSelectedChunkId(c.id)}
                    className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2 text-left text-xs ${
                      c.id === selectedChunkId
                        ? "bg-blue-50 font-semibold text-blue-800"
                        : "text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <span className="devanagari-text truncate">
                      {c.title_en || c.title_hi || c.slug}
                    </span>
                    <span className="text-[10px] text-slate-500">{c.status}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </aside>

        {/* Center Editor + Live Preview */}
        <section
          className={`space-y-3 ${rightPanel === "none" ? "lg:col-span-9" : "lg:col-span-6"}`}
        >
          {!selectedChunk ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-xs text-slate-500">
              Select a topic chunk from the left panel to begin editing and verification.
            </div>
          ) : (
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              {/* Action Toolbar */}
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="text-xs text-slate-500">
                  <span className="font-semibold text-slate-800">v{selectedChunk.version}</span>
                  {selectedChunk.page_start != null && (
                    <span className="ml-2">
                      Pages {selectedChunk.page_start}
                      {selectedChunk.page_end && selectedChunk.page_end !== selectedChunk.page_start
                        ? `–${selectedChunk.page_end}`
                        : ""}
                    </span>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {canEdit && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleSaveChunk}
                      className="inline-flex items-center gap-1 rounded-md bg-blue-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                    >
                      <Save className="h-3.5 w-3.5" />
                      <span>Save</span>
                    </button>
                  )}

                  {canVerify && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleVerifyChunk}
                      className="inline-flex items-center gap-1 rounded-md bg-emerald-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>Mark Verified</span>
                    </button>
                  )}

                  {canFlag && (
                    <button
                      type="button"
                      disabled={saving}
                      onClick={handleFlagChunk}
                      className="inline-flex items-center gap-1 rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-800 hover:bg-amber-100"
                    >
                      <Flag className="h-3.5 w-3.5" />
                      <span>Flag</span>
                    </button>
                  )}

                  {canSplitMerge && (
                    <>
                      <button
                        type="button"
                        onClick={() => setShowSplitModal(true)}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Scissors className="h-3.5 w-3.5" />
                        <span>Split</span>
                      </button>
                      <button
                        type="button"
                        disabled={!nextSiblingChunk || saving}
                        onClick={handleMergeWithNext}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                        title={
                          nextSiblingChunk
                            ? `Merge with next: ${nextSiblingChunk.title_en || nextSiblingChunk.slug}`
                            : "No next sibling chunk in this chapter"
                        }
                      >
                        <Merge className="h-3.5 w-3.5" />
                        <span>Merge Next</span>
                      </button>
                    </>
                  )}

                  <button
                    type="button"
                    onClick={() => setRightPanel((p) => (p === "pages" ? "none" : "pages"))}
                    className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                      rightPanel === "pages"
                        ? "border-blue-300 bg-blue-50 text-blue-700"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <ImageIcon className="h-3.5 w-3.5" />
                    <span>Pages</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setRightPanel((p) => (p === "metadata" ? "none" : "metadata"))}
                    className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                      rightPanel === "metadata"
                        ? "border-blue-300 bg-blue-50 text-blue-700"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <Tag className="h-3.5 w-3.5" />
                    <span>Metadata</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setRightPanel((p) => (p === "revisions" ? "none" : "revisions"))}
                    className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1.5 text-xs font-medium ${
                      rightPanel === "revisions"
                        ? "border-blue-300 bg-blue-50 text-blue-700"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <History className="h-3.5 w-3.5" />
                    <span>History</span>
                  </button>
                </div>
              </div>

              {/* Bilingual Title Inputs */}
              <div className="mb-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                <div>
                  <label className="block text-[11px] font-medium text-slate-600">Title (English)</label>
                  <input
                    type="text"
                    disabled={!canEdit}
                    value={titleEn}
                    onChange={(e) => setTitleEn(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs disabled:bg-slate-50"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-600">Title (Hindi / हिन्दी)</label>
                  <input
                    type="text"
                    disabled={!canEdit}
                    value={titleHi}
                    onChange={(e) => setTitleHi(e.target.value)}
                    className="devanagari-text mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-xs disabled:bg-slate-50"
                  />
                </div>
              </div>

              {/* Split Markdown Editor + Live KaTeX/Devanagari Preview */}
              <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
                <div className="flex flex-col">
                  <div className="mb-1 flex items-center justify-between text-[11px] font-medium text-slate-600">
                    <span>Markdown + LaTeX Source</span>
                    <span className="text-slate-400">Inline: $...$ · Block: $$...$$</span>
                  </div>
                  <textarea
                    rows={18}
                    disabled={!canEdit}
                    value={bodyMarkdown}
                    onChange={(e) => setBodyMarkdown(e.target.value)}
                    className="devanagari-text flex-1 rounded-lg border border-slate-300 p-3 font-mono text-xs leading-relaxed focus:border-blue-500 focus:outline-none disabled:bg-slate-50"
                  />
                  {canEdit && (
                    <input
                      type="text"
                      value={editReason}
                      onChange={(e) => setEditReason(e.target.value)}
                      placeholder="Optional edit note for Revision History..."
                      className="mt-2 w-full rounded-md border border-slate-200 px-2.5 py-1.5 text-xs"
                    />
                  )}
                </div>

                <div className="flex flex-col">
                  <div className="mb-1 text-[11px] font-medium text-slate-600">
                    Live KaTeX & Devanagari Preview
                  </div>
                  <div className="max-h-[470px] flex-1 overflow-y-auto rounded-lg border border-slate-200 bg-slate-50/60 p-4 text-sm">
                    <MarkdownMathPreview
                      markdown={bodyMarkdown}
                      titleEn={titleEn}
                      titleHi={titleHi}
                    />
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Optional Collapsible Right Drawer */}
        {rightPanel !== "none" && selectedChunk && (
          <aside className="lg:col-span-3">
            {rightPanel === "pages" && (
              <ReferencePageViewer pages={pages} loading={pagesLoading} />
            )}
            {rightPanel === "metadata" && (
              <MetadataDrawer
                chunk={selectedChunk}
                canEdit={canEdit}
                canEnrich={canEnrich}
                onSaveMetadata={async (payload) => {
                  const updated = await studioFetch<TopicChunkOut>(
                    `/api/studio/chunks/${selectedChunk.id}/metadata`,
                    {
                      method: "PATCH",
                      body: JSON.stringify(payload),
                    }
                  );
                  updateChunkInList(updated);
                }}
                onAutoEnrich={async (force) => {
                  const updated = await studioFetch<TopicChunkOut>(
                    `/api/studio/chunks/${selectedChunk.id}/enrich`,
                    {
                      method: "POST",
                      body: JSON.stringify({ force }),
                    }
                  );
                  updateChunkInList(updated);
                }}
              />
            )}
            {rightPanel === "revisions" && (
              <RevisionHistoryDrawer
                revisions={revisions}
                currentVersion={selectedChunk.version}
                loading={revisionsLoading}
                canRollback={canRollback}
                onRollback={async (revId, ver) => {
                  const restored = await studioFetch<TopicChunkOut>(
                    `/api/studio/chunks/${selectedChunk.id}/revisions/${revId}/rollback`,
                    {
                      method: "POST",
                      body: JSON.stringify({
                        expected_version: selectedChunk.version,
                        reason: `Restored v${ver} in Verification Studio`,
                      }),
                    }
                  );
                  updateChunkInList(restored);
                  setNotice(`Restored v${ver} as new version v${restored.version}.`);
                  await loadRevisionsForChunk(restored.id);
                }}
              />
            )}
          </aside>
        )}
      </div>

      {/* Visual Chunk Split Modal */}
      {showSplitModal && selectedChunk && (
        <ChunkSplitModal
          chunk={selectedChunk}
          onClose={() => setShowSplitModal(false)}
          onConfirm={async (payload) => {
            const res = await studioFetch<ChunkSplitOut>(
              `/api/studio/chunks/${selectedChunk.id}/split`,
              {
                method: "POST",
                body: JSON.stringify(payload),
              }
            );
            setNotice("Chunk split into two ordered topics.");
            await loadWorkspace(res.left_chunk.id);
          }}
        />
      )}
    </div>
  );
}
