import { apiRequest } from "@/lib/api/client";

import { configSchema, modelsSchema, readinessSchema } from "./schemas";

const NOT_READY_STATUS = 503;

export function getReadiness(signal: AbortSignal) {
  return apiRequest("/health/ready", readinessSchema, { signal, okStatuses: [NOT_READY_STATUS] });
}

export function getModels(signal: AbortSignal) {
  return apiRequest("/models", modelsSchema, { signal });
}

export function getConfig(signal: AbortSignal) {
  return apiRequest("/config", configSchema, { signal });
}
