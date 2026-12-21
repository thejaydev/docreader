import { cva } from "class-variance-authority";
import type { VariantProps } from "class-variance-authority";
import { LoaderCircle } from "lucide-react";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 border-2 border-foreground text-sm font-bold tracking-wider whitespace-nowrap uppercase transition-transform outline-none disabled:pointer-events-none disabled:border-dashed disabled:border-muted-foreground disabled:bg-background disabled:text-muted-foreground disabled:shadow-none motion-reduce:transition-none [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default:
          "bg-primary text-primary-foreground hover:bg-background hover:text-foreground hover:shadow-hard active:translate-x-1 active:translate-y-1 active:shadow-none",
        secondary:
          "bg-secondary text-secondary-foreground shadow-hard hover:bg-foreground hover:text-background active:translate-x-1 active:translate-y-1 active:shadow-none",
        destructive:
          "border-destructive bg-destructive text-destructive-foreground shadow-hard-destructive hover:bg-background hover:text-destructive active:translate-x-1 active:translate-y-1 active:shadow-none",
        ghost:
          "border-transparent hover:border-foreground hover:bg-foreground hover:text-background",
        link: "border-transparent underline decoration-2 underline-offset-4 hover:bg-foreground hover:text-background",
      },
      size: {
        default: "min-h-11 px-4 py-2",
        sm: "min-h-9 px-3 text-xs",
        icon: "size-11",
      },
    },
    compoundVariants: [
      { variant: "link", size: "default", className: "px-1" },
      { variant: "link", size: "sm", className: "px-1" },
    ],
    defaultVariants: { variant: "default", size: "default" },
  },
);

interface ButtonProps extends ComponentProps<"button">, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
}

function Button({
  className,
  variant,
  size,
  asChild = false,
  loading = false,
  disabled = false,
  children,
  ...props
}: ButtonProps) {
  const Comp = asChild ? Slot.Root : "button";
  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      disabled={disabled || loading}
      aria-busy={loading}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    >
      {asChild ? (
        children
      ) : (
        <>
          {loading && (
            <LoaderCircle aria-hidden="true" className="animate-spin motion-reduce:animate-none" />
          )}
          {children}
        </>
      )}
    </Comp>
  );
}

export { Button };
