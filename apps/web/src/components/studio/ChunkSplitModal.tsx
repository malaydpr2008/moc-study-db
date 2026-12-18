"use client";

import React, { useState, useMemo } from "react";
import { X, Scissors, Loader2 } from "lucide-react";
import { MarkdownMathPreview } from "./MarkdownMathPreview";
import type { TopicChunkOut } from "@/lib/types";

interface ChunkSplitModalProps {
  chunk: TopicChunkOut;
  onClose: () => void;
  onConfirm: (payload: {
    expected_version: number;
    left_body_markdown: string;
    right_body_markdown: string;
    left_title_en: string;
    left_title_hi: string;
    right_title_en: string;
    right_title_hi: string;
    reason: string;
  }) => Promise<void>;
}

export function ChunkSplitModal({ chunk, onClose, onConfirm }: ChunkSplitModalProps) {
  const lines = useMemo(() => chunk.body_markdown.split("\n"), [chunk.body_markdown]);
  const defaultSplitLine = Math.max(1, Math.floor(lines.length / 2));

  const [splitLine, setSplitLine] = useState(defaultSplitLine);
  const [leftTitleEn, setLeftTitleEn] = useState(chunk.title_en);
  const [leftTitleHi, setLeftTitleHi] = useState(chunk.title_hi);
  const [rightTitleEn, setRightTitleEn] = useState(
    chunk.title_en ? `${chunk.title_en} (Part 2)` : ""
  );
  const [rightTitleHi, setRightTitleHi] = useState(
    chunk.title_hi ? `${chunk.title_hi} (भाग 2)` : ""
  );
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const leftBody = useMemo(() => lines.slice(0, splitLine).join("\n").trim(), [lines, splitLine]);
  const rightBody = useMemo(() => lines.slice(splitLine).join("\n").trim(), [lines, splitLine]);

  const canSplit = leftBody.length > 0 && rightBody.length > 0 && !submitting;

  const handleConfirm = async () => {
    if (!canSplit) return;
    setSubmitting(true);
    setError(null);
    try {
      await onConfirm({
        expected_version: chunk.version,
        left_body_markdown: leftBody,
        right_body_markdown: rightBody,
        left_title_en: leftTitleEn,
        left_title_hi: leftTitleHi,
        right_title_en: rightTitleEn,
        right_title_hi: rightTitleHi,
        reason,
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to split chunk");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="flex max-h-[90vh] w-full max-w-5xl flex-col overflow-hidden rounded-xl bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Scissors className="h-4 w-4 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Visual Topic Chunk Splitter</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {error && (
            <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          <div className="mb-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-xs font-medium text-slate-700">
              <span>Split after line {splitLine} of {lines.length}</span>
              <span className="text-slate-500">Slide or pick a line to separate into two ordered chunks</span>
            </div>
            <input
              type="range"
              min={1}
              max={Math.max(1, lines.length - 1)}
              value={splitLine}
              onChange={(e) => setSplitLine(Number(e.target.value))}
              className="mt-2 w-full accent-blue-600"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-3.5">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-blue-700">
                Part 1 (Kept in current chunk)
              </div>
              <div className="mb-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                <input
                  type="text"
                  value={leftTitleEn}
                  onChange={(e) => setLeftTitleEn(e.target.value)}
                  placeholder="English Title"
                  className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  value={leftTitleHi}
                  onChange={(e) => setLeftTitleHi(e.target.value)}
                  placeholder="Hindi Title (हिन्दी)"
                  className="devanagari-text rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="max-h-64 overflow-y-auto rounded border border-slate-100 bg-slate-50 p-3 text-sm">
                <MarkdownMathPreview markdown={leftBody} />
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 p-3.5">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-emerald-700">
                Part 2 (Inserted immediately after)
              </div>
              <div className="mb-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                <input
                  type="text"
                  value={rightTitleEn}
                  onChange={(e) => setRightTitleEn(e.target.value)}
                  placeholder="English Title"
                  className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  value={rightTitleHi}
                  onChange={(e) => setRightTitleHi(e.target.value)}
                  placeholder="Hindi Title (हिन्दी)"
                  className="devanagari-text rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="max-h-64 overflow-y-auto rounded border border-slate-100 bg-slate-50 p-3 text-sm">
                <MarkdownMathPreview markdown={rightBody} />
              </div>
            </div>
          </div>

          <div className="mt-4">
            <label className="block text-xs font-medium text-slate-700">
              Edit Reason (optional — recorded in Revision History & Audit Log)
            </label>
            <input
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Separated worked example into its own topic"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-xs"
            />
          </div>
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-slate-200 bg-slate-50 px-5 py-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!canSplit}
            onClick={handleConfirm}
            className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {submitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            <span>Confirm Split</span>
          </button>
        </div>
      </div>
    </div>
  );
}
