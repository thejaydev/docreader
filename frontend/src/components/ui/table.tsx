import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

function Table({ className, ...props }: ComponentProps<"table">) {
  return (
    <div className="relative w-full overflow-x-auto border-2 border-foreground bg-card shadow-hard">
      <table
        className={cn("w-full min-w-[42rem] border-collapse text-left text-sm", className)}
        {...props}
      />
    </div>
  );
}

function TableHeader(props: ComponentProps<"thead">) {
  return <thead className="border-b-2 border-foreground" {...props} />;
}

function TableBody(props: ComponentProps<"tbody">) {
  return <tbody {...props} />;
}

function TableRow({ className, ...props }: ComponentProps<"tr">) {
  return (
    <tr className={cn("border-b border-foreground/40 last:border-b-0", className)} {...props} />
  );
}

function TableHead({ className, children, ...props }: ComponentProps<"th">) {
  return (
    <th
      scope="col"
      className={cn(
        "px-3 py-2 text-xs font-bold tracking-widest whitespace-nowrap uppercase",
        className,
      )}
      {...props}
    >
      {children}
    </th>
  );
}

function TableCell({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("px-3 py-3 align-middle", className)} {...props} />;
}

export { Table, TableBody, TableCell, TableHead, TableHeader, TableRow };
