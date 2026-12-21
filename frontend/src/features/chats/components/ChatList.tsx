import { MessageSquare, Plus } from "lucide-react";
import { Link, useNavigate } from "react-router";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatDateTime } from "@/lib/format/dateTime";

import { useChatPages } from "../hooks/useChatPages";
import { useCreateChat } from "../hooks/useChats";
import { ChatMenu } from "./ChatMenu";

/** The project page's Chats tab. */
export function ChatList({ projectId }: { projectId: string }) {
  const toasts = useToast();
  const navigate = useNavigate();
  const create = useCreateChat(projectId);
  const { chats, items, marker, loadMore, retry } = useChatPages(projectId);

  async function startChat() {
    if (create.isPending) return;
    try {
      const chat = await create.mutateAsync();
      await navigate(`/projects/${projectId}/chats/${chat.id}`);
    } catch (error) {
      toasts.show({ id: "chat-create-failed", kind: "error", ...describeRequestFailure(error) });
    }
  }

  const newChat = (
    <Button
      loading={create.isPending}
      onClick={() => {
        void startChat();
      }}
    >
      {!create.isPending && <Plus aria-hidden="true" />}
      New chat
    </Button>
  );

  return (
    <div className="space-y-3">
      {chats.isPending && (
        <div role="status" aria-label="Loading chats" className="space-y-3">
          <Skeleton className="h-14" />
          <Skeleton className="h-14" />
        </div>
      )}
      {chats.isError && !chats.isFetching && (
        <LoadFailure message="Couldn't load the chats." onRetry={retry} />
      )}
      {items?.length === 0 && (
        <div className="flex flex-col items-center gap-3 border-2 border-dashed border-foreground p-10 text-center">
          <p className="font-bold">No chats in this project yet</p>
          {newChat}
        </div>
      )}
      {items !== undefined && items.length > 0 && (
        <>
          <div className="flex justify-end">{newChat}</div>
          <ul className="space-y-3">
            {items.map((chat) => (
              <li
                key={chat.id}
                className="flex items-center gap-2 border-2 border-foreground bg-card pr-1"
              >
                <Link
                  to={`/projects/${projectId}/chats/${chat.id}`}
                  className="flex min-h-14 min-w-0 flex-1 items-center gap-3 p-3 hover:bg-muted"
                >
                  <MessageSquare aria-hidden="true" className="size-5 shrink-0" />
                  <span className="min-w-0 flex-1 text-sm font-bold break-words">{chat.title}</span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {formatDateTime(chat.created_at)}
                  </span>
                </Link>
                <ChatMenu chat={chat} />
              </li>
            ))}
          </ul>
        </>
      )}
      {chats.hasNextPage && (
        <div ref={marker}>
          <Button variant="link" size="sm" loading={chats.isFetchingNextPage} onClick={loadMore}>
            Show more
          </Button>
        </div>
      )}
    </div>
  );
}
