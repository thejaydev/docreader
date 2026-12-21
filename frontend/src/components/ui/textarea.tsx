import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "min-h-24 w-full min-w-0 border-2 border-input bg-card px-3 py-2 text-base text-card-foreground outline-none aria-invalid:border-destructive aria-invalid:shadow-hard-destructive",
        className,
      )}
      {...props}
    />
  );
}

export { Textarea };
