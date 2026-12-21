import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getGraphStatus, listRelations, startGraphBuild } from "../api";

// Slow enough to stay well inside the API's request limit while a build runs.
const BUILD_POLL_MS = 2000;
const graphKey = (projectId: string) => ["graph", projectId] as const;

export function useGraphStatus(projectId: string) {
  return useQuery({
    queryKey: graphKey(projectId),
    queryFn: ({ signal }) => getGraphStatus(projectId, signal),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? BUILD_POLL_MS : false;
    },
  });
}

export function useStartGraphBuild(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => startGraphBuild(projectId),
    onSettled: () => queryClient.invalidateQueries({ queryKey: graphKey(projectId) }),
  });
}

export function useRelations(projectId: string, enabled: boolean) {
  return useInfiniteQuery({
    // A new build replaces the relationships, so the status's build id is not needed: the status
    // refresh below invalidates this list through the shared key prefix.
    queryKey: [...graphKey(projectId), "relations"],
    queryFn: ({ pageParam, signal }) => listRelations(projectId, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
    enabled,
  });
}
