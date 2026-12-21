import { useId } from "react";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

interface CheckboxFieldProps extends Omit<ComponentProps<"input">, "type" | "id"> {
  label: string;
}

export function CheckboxField({ label, className, ...props }: CheckboxFieldProps) {
  const id = useId();
  return (
    <div className="flex min-h-11 items-center gap-3">
      <input
        id={id}
        type="checkbox"
        className={cn("size-5 shrink-0 cursor-pointer accent-foreground", className)}
        {...props}
      />
      <label htmlFor={id} className="cursor-pointer text-sm">
        {label}
      </label>
    </div>
  );
}
