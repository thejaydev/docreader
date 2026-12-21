import { z } from "zod";

import { apiRequest } from "@/lib/api/client";
import type { Strategy } from "@/lib/strategy";

import {
  indexingSchema,
  projectDocumentPageSchema,
  searchSchema,
  uploadLimitsSchema,
} from "./schemas";

const projectPath = (projectId: string) => `/projects/${encodeURIComponent(projectId)}`;
const documentPath = (documentId: string) => `/documents/${encodeURIComponent(documentId)}`;

export function listProjectDocuments(
  projectId: string,
  cursor: string | null,
  signal: AbortSignal,
) {
  const query = cursor === null ? "" : `?${new URLSearchParams({ cursor }).toString()}`;
  return apiRequest(`${projectPath(projectId)}/documents${query}`, projectDocumentPageSchema, {
    signal,
  });
}

export function getUploadLimits(signal: AbortSignal) {
  return apiRequest("/documents/limits", uploadLimitsSchema, { signal });
}

export function uploadDocument(projectId: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  form.append("project_id", projectId);
  return apiRequest("/documents", indexingSchema, { method: "POST", body: form });
}

export function reindexDocument(projectId: string, documentId: string) {
  return apiRequest(`${documentPath(documentId)}/index`, indexingSchema, {
    method: "POST",
    body: { project_id: projectId },
  });
}

export function removeFromProject(projectId: string, documentId: string) {
  const path = `${projectPath(projectId)}${documentPath(documentId)}`;
  return apiRequest(path, z.undefined(), { method: "DELETE" });
}

export function deleteDocument(documentId: string) {
  return apiRequest(documentPath(documentId), z.undefined(), { method: "DELETE" });
}

export function searchProject(projectId: string, query: string, strategy: Strategy) {
  return apiRequest(`${projectPath(projectId)}/search`, searchSchema, {
    method: "POST",
    body: { query, strategy },
  });
}
