import { STRATEGY_LABELS } from "@/lib/strategy";
import type { Strategy } from "@/lib/strategy";

/** How this project finds passages. It is a project setting, so it is only shown here. */
export function ChatStrategy({ strategy }: { strategy: Strategy | undefined }) {
  if (!strategy) return null;
  return (
    <p
      className="shrink-0 border border-border px-2 py-1 text-xs"
      title="Set in the project's settings"
    >
      {STRATEGY_LABELS[strategy]}
    </p>
  );
}
