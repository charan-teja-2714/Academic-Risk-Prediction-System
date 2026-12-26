import type {
  EngineeringHealthResponse,
  EngineeringSchemaResponse,
  EngineeringStatusResponse,
} from "../types/engineering";

const ENGINEERING_API_BASE = import.meta.env.VITE_ENGINEERING_API_BASE_URL || "/api/engineering";

async function engRequest<T>(path: string): Promise<T> {
  const res = await fetch(`${ENGINEERING_API_BASE}${path}`);
  if (!res.ok) {
    throw new Error(`Engineering API request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

/**
 * Isolated Engineering College API client.
 * Accesses ONLY /api/engineering/* endpoints — never calls OULAD or legacy demo APIs.
 */
export const engineeringApi = {
  getHealth: () => engRequest<EngineeringHealthResponse>("/health"),
  getStatus: () => engRequest<EngineeringStatusResponse>("/status"),
  getSchema: () => engRequest<EngineeringSchemaResponse>("/schema"),
};

