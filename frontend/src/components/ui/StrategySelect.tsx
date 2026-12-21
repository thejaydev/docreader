import type { ComponentProps } from "react";

import { NativeSelect } from "@/components/ui/select";
import { useStrategies } from "@/lib/hooks/useStrategies";
import { STRATEGY_LABELS, strategySchema } from "@/lib/strategy";
import type { Strategy } from "@/lib/strategy";

interface StrategySelectProps extends Omit<ComponentProps<"select">, "value" | "onChange"> {
  value: Strategy;
  onChange: (strategy: Strategy) => void;
}

/** Offers the built strategies; until they load, only the current one. */
export function StrategySelect({ value, onChange, ...props }: StrategySelectProps) {
  const available = useStrategies().data ?? [];
  const options = available.includes(value) ? available : [value, ...available];

  return (
    <NativeSelect
      aria-label="Retrieval strategy"
      {...props}
      value={value}
      onChange={(event) => {
        const chosen = strategySchema.safeParse(event.target.value);
        if (chosen.success) onChange(chosen.data);
      }}
    >
      {options.map((strategy) => (
        <option key={strategy} value={strategy}>
          {STRATEGY_LABELS[strategy]}
        </option>
      ))}
    </NativeSelect>
  );
}
