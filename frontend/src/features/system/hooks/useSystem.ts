import { useQuery } from "@tanstack/react-query";

import { getConfig, getModels, getReadiness } from "../api";

const READINESS_STALE_MS = 60_000;

export function useReadiness() {
  return useQuery({
    queryKey: ["system", "readiness"],
    queryFn: ({ signal }) => getReadiness(signal),
    staleTime: READINESS_STALE_MS,
  });
}

export function useModels() {
  return useQuery({ queryKey: ["system", "models"], queryFn: ({ signal }) => getModels(signal) });
}

export function useConfig() {
  return useQuery({ queryKey: ["system", "config"], queryFn: ({ signal }) => getConfig(signal) });
}
