import { NavLink } from "react-router";

import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

import { useChatPages } from "../hooks/useChatPages";

/** The chats under the open project's folder in the sidebar. */
export function SidebarChats({
  projectId,
  onNavigate,
}: {
  projectId: string;
  onNavigate?: () => void;
}) {
  const { chats, items, marker, loadMore, retry } = useChatPages(projectId);

  return (
    <div className="mt-1 ml-4 border-l border-muted-foreground">
      {chats.isPending && (
        <div role="status" aria-label="Loading chats">
          <Skeleton className="h-8" />
        </div>
      )}
      {chats.isError && !chats.isFetching && (
        <LoadFailure message="Couldn't load the chats." onRetry={retry} />
      )}
      <ul>
        {items?.map((chat) => (
          <li key={chat.id}>
            <NavLink
              to={`/projects/${projectId}/chats/${chat.id}`}
              onClick={onNavigate}
              title={chat.title}
              className={({ isActive }) =>
                cn(
                  "-ml-px block min-h-8 truncate border-l-4 py-1.5 pr-2 pl-3 text-xs",
                  isActive
                    ? "border-foreground bg-muted font-bold"
                    : "border-transparent text-muted-foreground hover:bg-muted hover:text-foreground",
                )
              }
            >
              {chat.title}
            </NavLink>
          </li>
        ))}
      </ul>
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
