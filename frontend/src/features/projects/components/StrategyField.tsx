import { useId } from "react";

import { Label } from "@/components/ui/label";
import { StrategySelect } from "@/components/ui/StrategySelect";
import { STRATEGY_HINTS } from "@/lib/strategy";
import type { Strategy } from "@/lib/strategy";

export function StrategyField({
  value,
  onChange,
}: {
  value: Strategy;
  onChange: (strategy: Strategy) => void;
}) {
  const id = useId();
  const hintId = useId();

  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Retrieval strategy</Label>
      <StrategySelect id={id} aria-describedby={hintId} value={value} onChange={onChange} />
      <p id={hintId} className="text-xs text-muted-foreground">
        {STRATEGY_HINTS[value]} Every chat in this project uses this.
      </p>
    </div>
  );
}
