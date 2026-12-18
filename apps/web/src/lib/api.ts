import type { ProblemDetail } from "./types";

export class StudioApiError extends Error {
  status: number;
  title: string;
  detail: string;

  constructor(problem: ProblemDetail) {
    super(problem.detail || problem.title || `HTTP ${problem.status}`);
    this.name = "StudioApiError";
    this.status = problem.status;
    this.title = problem.title || "Error";
    this.detail = problem.detail || this.message;
  }
}

export function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const parts = document.cookie.split(";").map((c) => c.trim());
  for (const part of parts) {
    if (part.startsWith(`${name}=`)) {
      return decodeURIComponent(part.slice(name.length + 1));
    }
  }
  return null;
}

export async function studioFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});

  const isFormData =
    typeof FormData !== "undefined" && options.body instanceof FormData;
  if (!isFormData && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
    const csrf = getCookie("csrftoken");
    if (csrf && !headers.has("X-CSRFToken")) {
      headers.set("X-CSRFToken", csrf);
    }
  }

  const res = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  if (!res.ok) {
    let problem: ProblemDetail = {
      status: res.status,
      title: res.statusText || "Request failed",
      detail: `Request failed with status ${res.status}`,
    };
    try {
      const data = await res.json();
      if (data && typeof data === "object") {
        problem = {
          status: data.status ?? res.status,
          title: data.title ?? res.statusText,
          detail: data.detail ?? JSON.stringify(data),
          type: data.type,
        };
      }
    } catch {
      // keep default problem
    }
    throw new StudioApiError(problem);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}
