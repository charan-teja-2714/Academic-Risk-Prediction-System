import type {
  BulkPredictionResponse,
  BulkValidationResponse,
  CheckpointDay,
  HistoryBatchDetail,
  HistoryResponse,
  IndividualPredictionResponse,
  OuladHealthResponse,
  OuladModelInfoResponse,
} from "../types/oulad";

const API_BASE = import.meta.env.VITE_OULAD_API_BASE_URL || "/api/oulad";

export class OuladApiError extends Error {
  status: number;
  errors?: string[];

  constructor(message: string, status: number, errors?: string[]) {
    super(message);
    this.name = "OuladApiError";
    this.status = status;
    this.errors = errors;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let errors: string[] | undefined;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (body.detail && typeof body.detail === "object") {
        if ("message" in body.detail) {
          message = String(body.detail.message);
        }
        if (Array.isArray(body.detail.errors)) {
          errors = body.detail.errors.map((e: unknown) =>
            typeof e === "string" ? e : JSON.stringify(e)
          );
        }
      } else if (Array.isArray(body.detail)) {
        message = body.detail
          .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc || []).join(".")}: ${d.msg || "invalid"}`)
          .join("; ");
      }
    } catch {
      const text = await res.text().catch(() => "");
      if (text) message = text;
    }
    throw new OuladApiError(message, res.status, errors);
  }
  return res.json() as Promise<T>;
}

export const ouladApi = {
  getHealth: () => request<OuladHealthResponse>("/health"),

  getModelInfo: () => request<OuladModelInfoResponse>("/model-info"),

  predictIndividual: (payload: {
    student_reference: string;
    checkpoint_day: CheckpointDay;
    features: Record<string, string | number | null>;
  }) =>
    request<IndividualPredictionResponse>("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  validateBulkFile: (file: File, checkpoint: CheckpointDay) => {
    const form = new FormData();
    form.append("file", file);
    form.append("checkpoint", String(checkpoint));
    return request<BulkValidationResponse>("/bulk/validate", {
      method: "POST",
      body: form,
    });
  },

  predictBulkFile: (file: File, checkpoint: CheckpointDay) => {
    const form = new FormData();
    form.append("file", file);
    form.append("checkpoint", String(checkpoint));
    return request<BulkPredictionResponse>("/predict/bulk", {
      method: "POST",
      body: form,
    });
  },

  getHistory: () => request<HistoryResponse>("/history"),

  getHistoryDetail: (batchId: string) =>
    request<HistoryBatchDetail>(`/history/${encodeURIComponent(batchId)}`),

  deleteHistoryBatch: (batchId: string) =>
    request<{ deleted: boolean; batch_id: string }>(
      `/history/${encodeURIComponent(batchId)}`,
      { method: "DELETE" }
    ),

  templateUrl: () => `${API_BASE}/bulk/template`,
  validationReportUrl: (validationId: string) =>
    `${API_BASE}/bulk/validation-report/${encodeURIComponent(validationId)}`,
  exportBatchUrl: (batchId: string) =>
    `${API_BASE}/bulk/${encodeURIComponent(batchId)}/export`,
};

