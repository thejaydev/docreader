import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

function Input({ className, type, ...props }: ComponentProps<"input">) {
  return (
    <input
      type={type}
      data-slot="input"
      className={cn(
        "min-h-11 w-full min-w-0 border-2 border-input bg-card px-3 py-1 text-base text-card-foreground outline-none placeholder:text-muted-foreground read-only:bg-muted read-only:text-muted-foreground disabled:cursor-not-allowed disabled:border-dashed disabled:text-muted-foreground aria-invalid:border-destructive aria-invalid:shadow-hard-destructive",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
