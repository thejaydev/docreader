import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Strategy } from "@/lib/strategy";

import { createChat, deleteChat, getChat, listChats, renameChat, setChatStrategy } from "../api";
import type { Chat } from "../schemas";

const listKey = (projectId: string) => ["chats", "list", projectId] as const;
const detailKey = (chatId: string) => ["chats", "detail", chatId] as const;

export function useChatList(projectId: string) {
  return useInfiniteQuery({
    queryKey: listKey(projectId),
    queryFn: ({ pageParam, signal }) => listChats(projectId, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export function useChat(chatId: string) {
  return useQuery({
    queryKey: detailKey(chatId),
    queryFn: ({ signal }) => getChat(chatId, signal),
  });
}

export function useCreateChat(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => createChat(projectId),
    onSuccess: (chat) => {
      queryClient.setQueryData(detailKey(chat.id), chat);
      return queryClient.invalidateQueries({ queryKey: listKey(projectId) });
    },
  });
}

export function useRenameChat(chat: Chat) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (title: string) => renameChat(chat.id, title),
    onSuccess: (renamed) => {
      queryClient.setQueryData(detailKey(chat.id), renamed);
      return queryClient.invalidateQueries({ queryKey: listKey(chat.project_id) });
    },
  });
}

export function useSetChatStrategy(chat: Chat) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (strategy: Strategy) => setChatStrategy(chat.id, strategy),
    onSuccess: (changed) => {
      queryClient.setQueryData(detailKey(chat.id), changed);
      return queryClient.invalidateQueries({ queryKey: listKey(chat.project_id) });
    },
  });
}

export function useDeleteChat(chat: Chat) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => deleteChat(chat.id),
    // Only the list is refetched: asking for the deleted chat again would just answer 404.
    onSuccess: () => queryClient.resetQueries({ queryKey: listKey(chat.project_id) }),
  });
}
