import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  addCase,
  approveDataset,
  cancelRun,
  deleteCase,
  deleteDataset,
  getDataset,
  getResult,
  getRun,
  listDatasets,
  listRuns,
  startRun,
  updateCase,
  uploadDataset,
} from "../api";
import type { CaseFields } from "../api";
import { isActive } from "../format";

const EVALUATION_KEY = ["evaluation"] as const;
const POLL_MS = 2000;

export function useDatasets() {
  return useQuery({
    queryKey: [...EVALUATION_KEY, "datasets"],
    queryFn: ({ signal }) => listDatasets(signal),
  });
}

export function useRuns() {
  return useQuery({
    queryKey: [...EVALUATION_KEY, "runs"],
    queryFn: ({ signal }) => listRuns(signal),
    refetchInterval: (query) => (query.state.data?.items.some(isActive) ? POLL_MS : false),
  });
}

export function useRun(id: string) {
  return useQuery({
    queryKey: [...EVALUATION_KEY, "run", id],
    queryFn: ({ signal }) => getRun(id, signal),
    refetchInterval: (query) => (query.state.data && isActive(query.state.data) ? POLL_MS : false),
  });
}

export function useResult(runId: string, caseId: string) {
  return useQuery({
    queryKey: [...EVALUATION_KEY, "result", runId, caseId],
    queryFn: ({ signal }) => getResult(runId, caseId, signal),
  });
}

function useRefresh() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: EVALUATION_KEY });
}

export function useStartRun() {
  return useMutation({ mutationFn: startRun, onSettled: useRefresh() });
}

export function useCancelRun() {
  return useMutation({ mutationFn: cancelRun, onSettled: useRefresh() });
}

export function useDataset(id: string) {
  return useQuery({
    queryKey: [...EVALUATION_KEY, "dataset", id],
    queryFn: ({ signal }) => getDataset(id, signal),
  });
}

export function useUploadDataset() {
  return useMutation({ mutationFn: uploadDataset, onSettled: useRefresh() });
}

export function useDeleteDataset() {
  return useMutation({ mutationFn: deleteDataset, onSuccess: useRefresh() });
}

export function useSaveCase(datasetId: string, caseId: string | null) {
  return useMutation({
    mutationFn: (fields: CaseFields) =>
      caseId === null ? addCase(datasetId, fields) : updateCase(datasetId, caseId, fields),
    onSettled: useRefresh(),
  });
}

export function useDeleteCase(datasetId: string) {
  return useMutation({
    mutationFn: (caseId: string) => deleteCase(datasetId, caseId),
    onSettled: useRefresh(),
  });
}

export function useApproveDataset() {
  return useMutation({ mutationFn: approveDataset, onSettled: useRefresh() });
}
