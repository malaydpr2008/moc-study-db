"use client";

import React, { useState, useEffect } from "react";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, ImageOff } from "lucide-react";
import type { BookPageOut } from "@/lib/types";

interface ReferencePageViewerProps {
  pages: BookPageOut[];
  loading?: boolean;
}

export function ReferencePageViewer({ pages, loading }: ReferencePageViewerProps) {
  const imagePages = pages.filter((p) => Boolean(p.page_image_url));
  const [index, setIndex] = useState(0);
  const [zoom, setZoom] = useState(100);

  useEffect(() => {
    setIndex(0);
    setZoom(100);
  }, [pages]);

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-xs text-slate-500">
        Loading reference pages...
      </div>
    );
  }

  if (imagePages.length === 0) {
    return (
      <div className="flex h-64 flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-center text-slate-500">
        <ImageOff className="mb-2 h-6 w-6 text-slate-400" />
        <p className="text-xs font-medium text-slate-600">No reference page images linked</p>
        <p className="mt-1 text-[11px] text-slate-400">
          Page images appear here automatically when a book bundle includes BookPage image scans.
        </p>
      </div>
    );
  }

  const current = imagePages[Math.min(index, imagePages.length - 1)];

  return (
    <div className="flex flex-col rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setIndex((i) => Math.max(0, i - 1))}
            disabled={index <= 0}
            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
            title="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <span className="text-xs font-medium text-slate-700">
            Page {current.page_number} ({index + 1}/{imagePages.length})
          </span>
          <button
            type="button"
            onClick={() => setIndex((i) => Math.min(imagePages.length - 1, i + 1))}
            disabled={index >= imagePages.length - 1}
            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
            title="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(50, z - 25))}
            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50"
            title="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <span className="w-10 text-center text-[11px] font-medium text-slate-600">{zoom}%</span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(250, z + 25))}
            className="rounded border border-slate-200 p-1 text-slate-600 hover:bg-slate-50"
            title="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="max-h-[540px] overflow-auto bg-slate-100 p-3">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={current.page_image_url!}
          alt={`Reference Page ${current.page_number}`}
          style={{ width: `${zoom}%`, maxWidth: "none" }}
          className="mx-auto rounded border border-slate-300 bg-white shadow-sm"
        />
      </div>
    </div>
  );
}
