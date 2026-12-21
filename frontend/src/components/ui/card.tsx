import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

function Card({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      data-slot="card"
      className={cn(
        "flex flex-col gap-4 border-2 border-foreground bg-card p-6 text-card-foreground shadow-hard-lg",
        className,
      )}
      {...props}
    />
  );
}

function CardTitle({
  className,
  children,
  as: Heading = "h1",
  ...props
}: ComponentProps<"h1"> & { as?: "h1" | "h2" | "h3" }) {
  return (
    <Heading
      data-slot="card-title"
      className={cn("text-3xl leading-tight font-bold tracking-tight uppercase", className)}
      {...props}
    >
      {children}
    </Heading>
  );
}

function CardDescription({ className, ...props }: ComponentProps<"p">) {
  return (
    <p
      data-slot="card-description"
      className={cn("text-sm text-muted-foreground", className)}
      {...props}
    />
  );
}

export { Card, CardDescription, CardTitle };
