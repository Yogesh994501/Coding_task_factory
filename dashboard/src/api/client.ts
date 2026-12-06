import type {
  AdapterItem,
  RejectedRecord,
  RunPipelinePayload,
  RunStatusResponse,
  TaskDetail,
  TaskListItem,
  ValidationSummary,
} from "../types";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let message = `HTTP ${res.status} from ${url}`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === "string") {
        message = body.detail;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const factoryApi = {
  getHealth: () => fetchJson<Record<string, unknown>>("/api/health"),
  getAdapters: () => fetchJson<AdapterItem[]>("/api/adapters"),
  getTasks: () => fetchJson<TaskListItem[]>("/api/tasks"),
  getTaskDetail: (slug: string, signal?: AbortSignal) =>
    fetchJson<TaskDetail>(`/api/tasks/${encodeURIComponent(slug)}`, { signal }),
  getSummary: () =>
    fetchJson<{ exists: boolean; summary: ValidationSummary | null }>("/api/summary"),
  getRejected: () => fetchJson<RejectedRecord[]>("/api/rejected"),
  getRunStatus: () => fetchJson<RunStatusResponse>("/api/run/status"),
  startRun: (payload: RunPipelinePayload) =>
    fetchJson<{ status: string; run_id: string }>("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  cancelRun: () =>
    fetchJson<{ cancel_requested: boolean }>("/api/run/cancel", {
      method: "POST",
    }),
};
