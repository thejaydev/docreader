import { MutationCache, QueryClient } from "@tanstack/react-query";

import { isTransientError } from "./errors";

// Shared here because creating or deleting in any feature changes the dashboard's counts.
export const STATS_KEY = ["stats"] as const;

const MAX_RETRIES = 2;
const RETRY_BASE_DELAY_MS = 500;
const RETRY_MAX_DELAY_MS = 4000;

export function shouldRetry(failureCount: number, error: Error): boolean {
  return failureCount < MAX_RETRIES && isTransientError(error);
}

export function retryDelay(attempt: number): number {
  return Math.min(RETRY_BASE_DELAY_MS * 2 ** attempt, RETRY_MAX_DELAY_MS);
}

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    mutationCache: new MutationCache({
      onSuccess: () => {
        void client.invalidateQueries({ queryKey: STATS_KEY });
      },
    }),
    defaultOptions: {
      queries: { retry: shouldRetry, retryDelay },
      mutations: { retry: false },
    },
  });
  return client;
}
