import { useToast } from "@/components/toast/toast";
import { StrategySelect } from "@/components/ui/StrategySelect";
import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useSetChatStrategy } from "../hooks/useChats";
import type { Chat } from "../schemas";

/** How this chat finds passages, from the next question on. */
export function ChatStrategy({ chat }: { chat: Chat }) {
  const toasts = useToast();
  const change = useSetChatStrategy(chat);

  return (
    <div className="w-44 shrink-0">
      <StrategySelect
        className="text-sm"
        value={change.isPending ? change.variables : chat.strategy}
        disabled={change.isPending}
        onChange={(strategy) => {
          change.mutate(strategy, {
            onError: (error) => {
              toasts.show({
                id: "chat-strategy-failed",
                kind: "error",
                ...describeRequestFailure(error),
              });
            },
          });
        }}
      />
    </div>
  );
}
