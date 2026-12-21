import { z } from "zod";

import { apiRequest } from "@/lib/api/client";
import type { Strategy } from "@/lib/strategy";

import {
  caseSchema,
  datasetDetailSchema,
  datasetListSchema,
  resultDetailSchema,
  runDetailSchema,
  runListSchema,
  runSchema,
} from "./schemas";

export interface NewRun {
  dataset_id: string;
  chunk_size: number;
  chunk_overlap: number;
  top_k: number;
  with_answers: boolean;
  with_ragas: boolean;
  strategy: Strategy;
}

function runPath(id: string): string {
  return `/evaluation/runs/${encodeURIComponent(id)}`;
}

export function listDatasets(signal: AbortSignal) {
  return apiRequest("/evaluation/datasets", datasetListSchema, { signal });
}

export function listRuns(signal: AbortSignal) {
  return apiRequest("/evaluation/runs", runListSchema, { signal });
}

export function getRun(id: string, signal: AbortSignal) {
  return apiRequest(runPath(id), runDetailSchema, { signal });
}

export function getResult(runId: string, caseId: string, signal: AbortSignal) {
  const path = `${runPath(runId)}/cases/${encodeURIComponent(caseId)}`;
  return apiRequest(path, resultDetailSchema, { signal });
}

export function startRun(run: NewRun) {
  return apiRequest("/evaluation/runs", runSchema, { method: "POST", body: run });
}

export function cancelRun(id: string) {
  return apiRequest(`${runPath(id)}/cancel`, runSchema, { method: "POST" });
}

export interface CaseFields {
  question: string;
  reference: string;
  reference_pages: number[];
  unanswerable: boolean;
}

function datasetPath(id: string): string {
  return `/evaluation/datasets/${encodeURIComponent(id)}`;
}

function casePath(datasetId: string, caseId: string): string {
  return `${datasetPath(datasetId)}/cases/${encodeURIComponent(caseId)}`;
}

export function getDataset(id: string, signal: AbortSignal) {
  return apiRequest(datasetPath(id), datasetDetailSchema, { signal });
}

export function uploadDataset({ file, title }: { file: File; title: string }) {
  const form = new FormData();
  form.append("file", file);
  form.append("title", title);
  return apiRequest("/evaluation/datasets", datasetDetailSchema, { method: "POST", body: form });
}

export function deleteDataset(id: string) {
  return apiRequest(datasetPath(id), z.undefined(), { method: "DELETE" });
}

export function addCase(datasetId: string, fields: CaseFields) {
  const path = `${datasetPath(datasetId)}/cases`;
  return apiRequest(path, caseSchema, { method: "POST", body: fields });
}

export function updateCase(datasetId: string, caseId: string, fields: CaseFields) {
  return apiRequest(casePath(datasetId, caseId), caseSchema, { method: "PATCH", body: fields });
}

export function deleteCase(datasetId: string, caseId: string) {
  return apiRequest(casePath(datasetId, caseId), z.undefined(), { method: "DELETE" });
}

export function approveDataset(id: string) {
  return apiRequest(`${datasetPath(id)}/approve`, datasetDetailSchema, { method: "POST" });
}
