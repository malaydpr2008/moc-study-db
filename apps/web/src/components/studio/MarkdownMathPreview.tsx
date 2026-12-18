"use client";

import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

interface MarkdownMathPreviewProps {
  markdown: string;
  titleEn?: string;
  titleHi?: string;
  className?: string;
}

class PreviewErrorBoundary extends React.Component<
  { children: React.ReactNode; fallbackText: string },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode; fallbackText: string }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message || "Preview render error" };
  }

  componentDidUpdate(prevProps: { fallbackText: string }) {
    if (prevProps.fallbackText !== this.props.fallbackText && this.state.hasError) {
      this.setState({ hasError: false, message: "" });
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <div className="font-semibold">Live preview warning</div>
          <p className="mt-1 text-xs">{this.state.message}</p>
          <pre className="mt-2 whitespace-pre-wrap rounded bg-white p-2 text-xs text-slate-700">
            {this.props.fallbackText}
          </pre>
        </div>
      );
    }
    return this.props.children;
  }
}

export function MarkdownMathPreview({
  markdown,
  titleEn,
  titleHi,
  className = "",
}: MarkdownMathPreviewProps) {
  return (
    <div className={`devanagari-text studio-prose ${className}`}>
      {(titleEn || titleHi) && (
        <div className="mb-4 border-b border-slate-200 pb-3">
          {titleEn && <h1 className="!mt-0 !mb-1 text-xl font-bold text-slate-900">{titleEn}</h1>}
          {titleHi && <div className="text-lg font-semibold text-slate-700">{titleHi}</div>}
        </div>
      )}

      {!markdown.trim() ? (
        <p className="text-sm italic text-slate-400">Start typing Markdown or LaTeX ($...$ / $$...$$) to preview...</p>
      ) : (
        <PreviewErrorBoundary fallbackText={markdown}>
          <ReactMarkdown
            remarkPlugins={[remarkGfm, remarkMath]}
            rehypePlugins={[
              [
                rehypeKatex,
                {
                  strict: false,
                  throwOnError: false,
                  errorColor: "#b91c1c",
                },
              ],
            ]}
          >
            {markdown}
          </ReactMarkdown>
        </PreviewErrorBoundary>
      )}
    </div>
  );
}
