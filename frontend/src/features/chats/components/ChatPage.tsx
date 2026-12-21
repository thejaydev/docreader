import { Link, useNavigate, useParams } from "react-router";
import { z } from "zod";

import { InHeader } from "@/components/layout/InHeader";
import { useErrorToast } from "@/components/toast/useErrorToast";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/errors";
import type { Strategy } from "@/lib/strategy";

import { useChat } from "../hooks/useChats";
import { ChatMenu } from "./ChatMenu";
import { ChatStrategy } from "./ChatStrategy";
import { Conversation } from "./Conversation";

const paramsSchema = z.object({ projectId: z.uuid(), chatId: z.uuid() });

function MissingChat({ projectPath }: { projectPath: string }) {
  return (
    <div className="flex flex-col items-start gap-4">
      <p className="text-lg font-bold">This chat doesn't exist.</p>
      <Link to={projectPath} className="text-sm underline">
        Back
      </Link>
    </div>
  );
}

function LoadedChat({
  projectId,
  chatId,
  projectName,
  strategy,
}: {
  projectId: string;
  chatId: string;
  projectName: string | undefined;
  strategy: Strategy | undefined;
}) {
  const navigate = useNavigate();
  const chat = useChat(chatId);
  const projectPath = `/projects/${projectId}`;
  const missing = chat.error instanceof ApiError && chat.error.status === 404;
  useErrorToast(missing ? null : chat.error, "chat-load-error");

  // A chat opened under another project's address is treated as not there.
  if (missing || (chat.data && chat.data.project_id !== projectId)) {
    return <MissingChat projectPath={projectPath} />;
  }
  if (chat.isPending) {
    return (
      <div role="status" aria-label="Loading chat" className="mx-auto max-w-3xl space-y-4">
        <Skeleton className="h-8 w-64 max-w-full" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (!chat.data) {
    return (
      <LoadFailure
        message="Couldn't load this chat."
        onRetry={() => {
          void chat.refetch();
        }}
      />
    );
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-9rem)] max-w-3xl flex-col gap-6">
      <InHeader>
        <div className="flex min-w-0 items-center gap-2">
          <Link
            to={projectPath}
            className="hidden max-w-48 shrink-0 truncate text-sm text-muted-foreground underline sm:block"
          >
            {projectName ?? "Project"}
          </Link>
          <span aria-hidden="true" className="hidden text-muted-foreground sm:inline">
            /
          </span>
          <h1
            title={chat.data.title}
            className="min-w-0 truncate text-base font-bold tracking-tight uppercase md:text-lg"
          >
            {chat.data.title}
          </h1>
          <ChatMenu
            chat={chat.data}
            onDeleted={() => {
              void navigate(projectPath, { replace: true });
            }}
          />
          <ChatStrategy strategy={strategy} />
        </div>
      </InHeader>
      <Conversation chatId={chatId} projectPath={projectPath} />
    </div>
  );
}

export function ChatPage({
  projectName,
  strategy,
}: {
  projectName: string | undefined;
  strategy?: Strategy;
}) {
  const params = paramsSchema.safeParse(useParams());
  if (!params.success) return <MissingChat projectPath="/" />;
  return (
    <LoadedChat
      key={params.data.chatId}
      {...params.data}
      projectName={projectName}
      strategy={strategy}
    />
  );
}
