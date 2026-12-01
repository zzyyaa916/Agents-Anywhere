import { apiClient } from "@/lib/api";
export type Checkpoint = {
    id: string;
    sessionId: string;
    name: string;
    createdAt: string;
    bytes: number;
    position: {
        itemId: string;
        orderSeq: number;
        updatedSeq: number;
    } | null;
    reviewRound?: number | null;
};
export type CheckpointTarget = {
    runtime: string;
    runtimeId: string;
    selections: Record<string, string | null>;
};
const path = (session: string) => `/sessions/${encodeURIComponent(session)}/checkpoints`;
export const checkpointsApi = {
    list: (token: string, session: string) => apiClient.get<{
        checkpoints: Checkpoint[];
    }>(path(session), { token }),
    create: (token: string, session: string, operationId: string, name?: string) => apiClient.post<Checkpoint>(path(session), { operationId, ...(name?.trim() ? { name: name.trim() } : {}) }, { token }),
    rename: (token: string, session: string, id: string, name: string) => apiClient.patch<Checkpoint>(`${path(session)}/${encodeURIComponent(id)}`, { name }, { token }),
    delete: (token: string, session: string, id: string) => apiClient.delete(`${path(session)}/${encodeURIComponent(id)}`, { token }),
    restore: (token: string, session: string, id: string, operationId: string) => apiClient.post<{
        status: string;
        message: string;
    }>(`${path(session)}/${encodeURIComponent(id)}/restore`, { operationId }, { token }),
    fork: (token: string, session: string, id: string, operationId: string, target: CheckpointTarget) => apiClient.post<{
        candidates: {
            sessionId: string | null;
            phase: string;
        }[];
    }>(`${path(session)}/${encodeURIComponent(id)}/fork`, { operationId, target }, { token }),
};
