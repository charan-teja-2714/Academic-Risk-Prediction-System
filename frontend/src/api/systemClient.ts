import type { SystemHealthResponse } from "../types/system";

const SYSTEM_API_BASE = import.meta.env.VITE_SYSTEM_API_BASE_URL || "/api";

export const systemApi = {
  getHealth: async (): Promise<SystemHealthResponse> => {
    const res = await fetch(`${SYSTEM_API_BASE}/health`);
    if (!res.ok) {
      throw new Error(`Health check failed (${res.status})`);
    }
    return res.json() as Promise<SystemHealthResponse>;
  },
};

