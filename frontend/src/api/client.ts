import type {
  AcademicSchemaConfig,
  BatchListItem,
  BatchSummaryResponse,
  ModelInfoResponse,
  PaginatedStudentsResponse,
  RiskCategory,
  StudentDetailResponse,
  UploadValidationResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let detail: unknown = undefined;
    try {
      const body = await res.json();
      detail = body.detail;
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (body.detail && typeof body.detail === "object" && "message" in body.detail) {
        message = String((body.detail as { message: unknown }).message);
      } else if (Array.isArray(body.detail)) {
        message = body.detail
          .map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc || []).join(".")}: ${d.msg || "invalid"}`)
          .join("; ");
      }
    } catch {
      const text = await res.text().catch(() => "");
      if (text) message = text;
    }
    throw new ApiError(message, res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () =>
    request<{ status: string; model_version?: string; is_demo_model?: boolean; academic_level?: string }>(
      "/health"
    ),

  getModelInfo: () => request<ModelInfoResponse>("/model-info"),

  getSchema: () => request<AcademicSchemaConfig>("/schema"),

  updateSchema: (schema: AcademicSchemaConfig) =>
    request<AcademicSchemaConfig>("/schema", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(schema),
    }),

  resetSchema: () =>
    request<AcademicSchemaConfig>("/schema/reset", {
      method: "POST",
    }),

  validateExcelUpload: (file: File, sheetName?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (sheetName) form.append("sheet_name", sheetName);
    return request<UploadValidationResponse>("/uploads/validate", {
      method: "POST",
      body: form,
    });
  },

  loadDemoDataset: (variant: "valid" | "custom_headers" | "errors" = "valid") =>
    request<UploadValidationResponse>(`/uploads/demo?variant=${encodeURIComponent(variant)}`, {
      method: "POST",
    }),

  revalidateUpload: (uploadId: string, sheetName: string | null, columnOverrides: Record<string, string>) =>
    request<UploadValidationResponse>(`/uploads/${encodeURIComponent(uploadId)}/revalidate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sheet_name: sheetName, column_overrides: columnOverrides }),
    }),

  processUpload: (uploadId: string, batchLabel?: string) =>
    request<{
      batch_id: string;
      label: string;
      student_count: number;
      risk_counts: Record<RiskCategory, number>;
      avg_predicted_score: number;
      is_demo: boolean;
      model_version: string;
    }>(`/uploads/${encodeURIComponent(uploadId)}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ batch_label: batchLabel || null }),
    }),

  listBatches: () => request<BatchListItem[]>("/batches"),

  getBatchSummary: (batchId: string) =>
    request<BatchSummaryResponse>(`/batches/${encodeURIComponent(batchId)}`),

  deleteBatch: (batchId: string) =>
    request<{ deleted: boolean; batch_id: string }>(`/batches/${encodeURIComponent(batchId)}`, {
      method: "DELETE",
    }),

  listBatchStudents: (
    batchId: string,
    params: {
      search?: string;
      risk?: "All" | RiskCategory;
      program?: string;
      section?: string;
      sort_by?: string;
      sort_dir?: "asc" | "desc";
      page?: number;
      page_size?: number;
    }
  ) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.risk) qs.set("risk", params.risk);
    if (params.program) qs.set("program", params.program);
    if (params.section) qs.set("section", params.section);
    if (params.sort_by) qs.set("sort_by", params.sort_by);
    if (params.sort_dir) qs.set("sort_dir", params.sort_dir);
    qs.set("page", String(params.page ?? 1));
    qs.set("page_size", String(params.page_size ?? 25));
    return request<PaginatedStudentsResponse>(`/batches/${encodeURIComponent(batchId)}/students?${qs.toString()}`);
  },

  getStudentDetail: (recordId: number) => request<StudentDetailResponse>(`/students/${recordId}`),

  getReportDownloadUrl: (batchId: string, format: "xlsx" | "csv") =>
    `${API_BASE}/batches/${encodeURIComponent(batchId)}/report?format=${format}`,

  getSampleDownloadUrl: (sampleKey: "valid" | "custom_headers" | "errors") =>
    `${API_BASE}/uploads/sample-files/${sampleKey}`,
};

