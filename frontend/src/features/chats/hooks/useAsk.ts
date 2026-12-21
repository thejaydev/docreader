import { useQueryClient } from "@tanstack/react-query";
import type { InfiniteData, QueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { useToast } from "@/components/toast/toast";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { readServerEvents } from "@/lib/api/sse";
import type { ServerEvent } from "@/lib/api/sse";
import { useCountdown } from "@/lib/hooks/useCountdown";
import { stepSchema } from "@/lib/steps";
import type { AgentStep } from "@/lib/steps";

import { askQuestion } from "../api";
import { errorEventSchema, messageSchema, sourcesEventSchema, tokenEventSchema } from "../schemas";
import type { Message, MessagePage, Source } from "../schemas";
import { messagesKey } from "./useMessages";

/** The exchange being streamed right now. */
export interface LiveExchange {
  content: string;
  question: Message | null;
  sources: Source[] | null;
  steps: AgentStep[];
  answer: string;
}

type History = InfiniteData<MessagePage, string | null>;

function remember(queryClient: QueryClient, chatId: string, ...newestFirst: Message[]) {
  queryClient.setQueryData<History>(messagesKey(chatId), (history) => {
    const [first, ...rest] = history?.pages ?? [];
    if (!history || !first) return history;
    const added = new Set(newestFirst.map((message) => message.id));
    const kept = first.items.filter((message) => !added.has(message.id));
    return { ...history, pages: [{ ...first, items: [...newestFirst, ...kept] }, ...rest] };
  });
}

function stoppedAnswer(question: Message, exchange: LiveExchange): Message {
  return {
    ...question,
    id: `stopped-${question.id}`,
    role: "assistant",
    status: "stopped",
    content: exchange.answer,
    sources: exchange.sources ?? [],
    steps: exchange.steps,
  };
}

export function useAsk(chatId: string) {
  const queryClient = useQueryClient();
  const toasts = useToast();
  const [live, setLive] = useState<LiveExchange | null>(null);
  const controller = useRef<AbortController | null>(null);
  const { secondsLeft, start: startCountdown } = useCountdown();

  // Leaving the chat closes the connection, which stops the answer.
  useEffect(() => () => controller.current?.abort(), []);

  function refreshChat() {
    // The first question renames the chat, so its title and the lists are read again.
    void queryClient.invalidateQueries({ queryKey: ["chats", "detail", chatId] });
    void queryClient.invalidateQueries({ queryKey: ["chats", "list"] });
  }

  /** Returns false when the question never reached the chat, so the text can be kept. */
  async function ask(content: string): Promise<boolean> {
    if (controller.current !== null) return false;
    const current = new AbortController();
    controller.current = current;
    const exchange: LiveExchange = {
      content,
      question: null,
      sources: null,
      steps: [],
      answer: "",
    };
    // Added to the history only as the live copy is removed, so nothing shows twice.
    const outcome: { saved: Message[] | null } = { saved: null };
    const show = () => {
      setLive({ ...exchange });
    };

    function apply({ event, data }: ServerEvent) {
      const payload: unknown = JSON.parse(data);
      if (event === "question") {
        exchange.question = messageSchema.parse(payload);
        refreshChat();
      } else if (event === "step") {
        exchange.steps = [...exchange.steps, stepSchema.parse(payload)];
      } else if (event === "sources") {
        exchange.sources = sourcesEventSchema.parse(payload).sources;
      } else if (event === "token") {
        exchange.answer += tokenEventSchema.parse(payload).text;
      } else if (event === "done" || event === "error") {
        const answer =
          event === "done" ? messageSchema.parse(payload) : errorEventSchema.parse(payload).answer;
        if (answer && exchange.question) outcome.saved = [answer, exchange.question];
      }
      show();
    }

    show();
    try {
      await queryClient.cancelQueries({ queryKey: messagesKey(chatId) });
      const stream = await askQuestion(chatId, content, current.signal);
      for await (const event of readServerEvents(stream, current.signal)) apply(event);
      if (outcome.saved === null && !current.signal.aborted)
        throw new Error("The stream ended early.");
    } catch (error) {
      if (error instanceof ApiError && error.status === 429 && error.retryAfterSeconds) {
        startCountdown(error.retryAfterSeconds);
      }
      if (!current.signal.aborted) {
        const failure =
          exchange.question === null
            ? describeRequestFailure(error)
            : { message: "The connection was lost while answering." };
        toasts.show({ id: "ask-failed", kind: "error", ...failure });
      }
    } finally {
      controller.current = null;
      if (outcome.saved === null && current.signal.aborted && exchange.question) {
        outcome.saved = [stoppedAnswer(exchange.question, exchange), exchange.question];
      }
      if (outcome.saved) remember(queryClient, chatId, ...outcome.saved);
      else void queryClient.invalidateQueries({ queryKey: messagesKey(chatId) });
      setLive(null);
      refreshChat();
    }
    return exchange.question !== null;
  }

  return {
    live,
    waitSeconds: secondsLeft,
    ask,
    stop: () => {
      controller.current?.abort();
    },
  };
}
