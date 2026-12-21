import { ArrowDown } from "lucide-react";
import { useCallback } from "react";

import { StepList } from "@/components/ui/AgentSteps";
import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import { useReachEnd } from "@/lib/hooks/useReachEnd";
import { describeStep } from "@/lib/steps";

import { useAsk } from "../hooks/useAsk";
import type { LiveExchange } from "../hooks/useAsk";
import { useFollowLatest } from "../hooks/useFollowLatest";
import { useMessages } from "../hooks/useMessages";
import type { Message } from "../schemas";
import { AnswerText } from "./AnswerText";
import { Composer } from "./Composer";
import { AnswerTurn, QuestionBubble } from "./Turns";

function phaseOf(live: LiveExchange): string {
  if (live.sources !== null) return "Writing…";
  const latest = live.steps.at(-1);
  return latest ? describeStep(latest) : "Searching sources…";
}

function LiveTurn({ live }: { live: LiveExchange }) {
  return (
    <>
      <QuestionBubble content={live.content} />
      <div className="space-y-2">
        {live.answer ? (
          <AnswerText content={live.answer} sources={live.sources ?? []} listUncited={false} />
        ) : live.steps.length > 0 && live.sources === null ? (
          <div className="space-y-2 border-2 border-foreground p-3">
            <p className="animate-pulse text-sm font-bold uppercase motion-reduce:animate-none">
              Working…
            </p>
            <StepList steps={live.steps} label="Steps so far" />
          </div>
        ) : (
          <p className="animate-pulse text-sm text-muted-foreground motion-reduce:animate-none">
            {phaseOf(live)}
          </p>
        )}
      </div>
    </>
  );
}

export function Conversation({ chatId, projectPath }: { chatId: string; projectPath: string }) {
  const history = useMessages(chatId);
  const { live, waitSeconds, ask, stop } = useAsk(chatId);

  const saved: Message[] = history.data?.pages.flatMap((page) => page.items) ?? [];
  // While an exchange is live, a refetched copy of it is left out.
  const messages = saved
    .filter(
      (message) => !live || (message.id !== live.question?.id && message.status !== "streaming"),
    )
    .reverse();
  const writingElsewhere = messages.some((message) => message.status === "streaming");
  const { following, jumpToLatest } = useFollowLatest(live?.answer ?? messages.length);

  const { fetchNextPage } = history;
  const loadOlder = useCallback(() => {
    void fetchNextPage();
  }, [fetchNextPage]);
  const top = useReachEnd(loadOlder, history.hasNextPage && !history.isFetchingNextPage);

  function retry(index: number) {
    const question = messages[index - 1];
    if (question?.role === "user") void ask(question.content);
  }

  return (
    <div className="flex flex-1 flex-col gap-6">
      {history.hasNextPage && (
        <div ref={top} className="text-center">
          <Button variant="link" size="sm" loading={history.isFetchingNextPage} onClick={loadOlder}>
            Load older messages
          </Button>
        </div>
      )}
      {history.isPending && (
        <div role="status" aria-label="Loading messages" className="space-y-4">
          <Skeleton className="ml-auto h-12 w-2/3" />
          <Skeleton className="h-28" />
        </div>
      )}
      {history.isError && !history.data && (
        <LoadFailure
          message="Couldn't load the messages."
          onRetry={() => {
            void history.refetch();
          }}
        />
      )}
      {history.data && messages.length === 0 && !live && (
        <p className="m-auto text-center font-bold">Ask a question about your sources</p>
      )}
      {messages.map((message, index) =>
        message.role === "user" ? (
          <QuestionBubble key={message.id} content={message.content} />
        ) : (
          <AnswerTurn
            key={message.id}
            message={message}
            projectPath={projectPath}
            onRetry={
              index === messages.length - 1 && !live
                ? () => {
                    retry(index);
                  }
                : undefined
            }
          />
        ),
      )}
      {live && <LiveTurn live={live} />}
      <p role="status" className="sr-only">
        {live ? phaseOf(live) : ""}
      </p>
      <div className="sticky bottom-0 mt-auto space-y-2 bg-background pt-2 pb-1">
        {!following && (
          <div className="flex justify-center">
            <Button variant="secondary" size="sm" onClick={jumpToLatest}>
              <ArrowDown aria-hidden="true" />
              Latest
            </Button>
          </div>
        )}
        <Composer
          disabled={!history.data || writingElsewhere}
          answering={live !== null}
          waitSeconds={waitSeconds}
          onAsk={ask}
          onStop={stop}
        />
      </div>
    </div>
  );
}
