import { useInfiniteQuery } from "@tanstack/react-query";

import { listMessages } from "../api";

const STILL_WRITING_POLL_MS = 1500;

export const messagesKey = (chatId: string) => ["chats", "messages", chatId] as const;

export function useMessages(chatId: string) {
  return useInfiniteQuery({
    queryKey: messagesKey(chatId),
    queryFn: ({ pageParam, signal }) => listMessages(chatId, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
    // An answer being written elsewhere is watched until it is finished.
    refetchInterval: (query) =>
      query.state.data?.pages[0]?.items.some((message) => message.status === "streaming")
        ? STILL_WRITING_POLL_MS
        : false,
  });
}
