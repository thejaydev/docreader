import { useCallback } from "react";

import { useErrorToast } from "@/components/toast/useErrorToast";
import { useReachEnd } from "@/lib/hooks/useReachEnd";

import { useChatList } from "./useChats";

/** A project's chats with scroll loading, shared by the tab and the sidebar. */
export function useChatPages(projectId: string) {
  const chats = useChatList(projectId);
  useErrorToast(chats.error, "chats-load-error");
  const { fetchNextPage, hasNextPage, isFetchingNextPage, isError } = chats;
  const loadMore = useCallback(() => {
    void fetchNextPage();
  }, [fetchNextPage]);
  const marker = useReachEnd(loadMore, hasNextPage && !isFetchingNextPage && !isError);
  const items = chats.data?.pages.flatMap((page) => page.items);
  const retry = () => {
    void (items === undefined ? chats.refetch() : fetchNextPage());
  };
  return { chats, items, marker, loadMore, retry };
}
