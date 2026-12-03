import { apiClient } from "@/lib/api";
export type ResumeView = {
  enabled: boolean;
  available: boolean;
  reason: string | null;
  pending: {
    id: string;
    state: string;
    type: string;
    runtime: string;
    attempt: number;
    resetsAt: string | null;
    error?: string;
  } | null;
  queue: { id: string; state: string; origin: string }[];
};
const path = (id: string) => `/sessions/${encodeURIComponent(id)}/auto-resume`;
export const autoResumeApi = {
  get: (token: string, id: string) =>
    apiClient.get<ResumeView>(path(id), { token }),
  set: (token: string, id: string, enabled: boolean) =>
    apiClient.patch<ResumeView>(path(id), { enabled }, { token }),
  queue: (token: string, id: string, body: Record<string, unknown>) =>
    apiClient.put<ResumeView>(path(id) + "/queue", body, { token }),
};
