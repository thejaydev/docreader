import { apiRequest } from "@/lib/api/client";

import { graphBuildSchema, graphStatusSchema, relationPageSchema } from "./schemas";

const graphPath = (projectId: string) => `/projects/${encodeURIComponent(projectId)}/graph`;

export function getGraphStatus(projectId: string, signal: AbortSignal) {
  return apiRequest(graphPath(projectId), graphStatusSchema, { signal });
}

export function startGraphBuild(projectId: string) {
  return apiRequest(graphPath(projectId), graphBuildSchema, {
    method: "POST",
    okStatuses: [202],
  });
}

export function listRelations(projectId: string, cursor: string | null, signal: AbortSignal) {
  const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
  return apiRequest(`${graphPath(projectId)}/relations${query}`, relationPageSchema, { signal });
}
