import { cva } from "class-variance-authority";
import type { VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 border-2 px-1.5 py-0.5 text-xs font-bold tracking-wider whitespace-nowrap uppercase [&_svg]:size-3",
  {
    variants: {
      variant: {
        solid: "border-foreground bg-foreground text-background",
        outline: "border-foreground bg-background text-foreground",
        dashed: "border-dashed border-foreground bg-background text-foreground",
        destructive: "border-destructive bg-destructive text-destructive-foreground",
      },
    },
    defaultVariants: { variant: "outline" },
  },
);

function Badge({
  className,
  variant,
  ...props
}: ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge };
