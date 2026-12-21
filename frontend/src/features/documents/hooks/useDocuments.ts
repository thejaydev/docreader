import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import type { Strategy } from "@/lib/strategy";

import {
  deleteDocument,
  getUploadLimits,
  listProjectDocuments,
  reindexDocument,
  removeFromProject,
  searchProject,
  uploadDocument,
} from "../api";

// Slow enough to stay well inside the API's request limit while a file is indexed.
const INDEXING_POLL_MS = 2000;
const ALL_DOCUMENTS = ["documents"] as const;

export function useProjectDocuments(projectId: string) {
  return useInfiniteQuery({
    queryKey: [...ALL_DOCUMENTS, "project", projectId],
    queryFn: ({ pageParam, signal }) => listProjectDocuments(projectId, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
    refetchInterval: (query) => {
      const indexing = query.state.data?.pages.some((page) =>
        page.items.some((item) => item.index_status === "indexing"),
      );
      return indexing ? INDEXING_POLL_MS : false;
    },
  });
}

export function useUploadLimits() {
  return useQuery({
    queryKey: [...ALL_DOCUMENTS, "limits"],
    queryFn: ({ signal }) => getUploadLimits(signal),
  });
}

/** Ask for the sources again after something outside this feature changed them. */
export function useRefreshSources() {
  const queryClient = useQueryClient();
  return useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ALL_DOCUMENTS });
  }, [queryClient]);
}

export function useUploadDocument(projectId: string) {
  const refresh = useRefreshSources();
  return useMutation({
    mutationFn: (file: File) => uploadDocument(projectId, file),
    onSuccess: refresh,
  });
}

export type SourceAction = "reindex" | "remove" | "delete";

export function useSourceAction(projectId: string) {
  const refresh = useRefreshSources();
  return useMutation({
    mutationFn: async ({ action, documentId }: { action: SourceAction; documentId: string }) => {
      if (action === "reindex") await reindexDocument(projectId, documentId);
      else if (action === "remove") await removeFromProject(projectId, documentId);
      else await deleteDocument(documentId);
    },
    onSettled: refresh,
  });
}

export function useSearchProject(projectId: string) {
  return useMutation({
    mutationFn: ({ query, strategy }: { query: string; strategy: Strategy }) =>
      searchProject(projectId, query, strategy),
  });
}
