import { CircleCheck, CircleX, LoaderCircle, TriangleAlert, WifiOff } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

import { useReadiness } from "../hooks/useSystem";

interface PillView {
  label: string;
  Icon: LucideIcon;
  className: string;
  spin?: boolean;
}

const VIEWS = {
  checking: { label: "Checking…", Icon: LoaderCircle, className: "", spin: true },
  ready: { label: "System ready", Icon: CircleCheck, className: "" },
  degraded: { label: "Needs attention", Icon: TriangleAlert, className: "border-dashed" },
  not_ready: {
    label: "Not ready",
    Icon: CircleX,
    className: "border-destructive text-destructive",
  },
  offline: {
    label: "Disconnected",
    Icon: WifiOff,
    className: "border-destructive text-destructive",
  },
} satisfies Record<string, PillView>;

export function ReadinessPill() {
  const query = useReadiness();
  let view: PillView = VIEWS.checking;
  if (query.isSuccess) view = VIEWS[query.data.status];
  else if (query.isError && !query.isFetching) view = VIEWS.offline;

  return (
    <p
      role="status"
      className={cn(
        "inline-flex items-center gap-2 border-2 border-foreground bg-background px-2.5 py-1 text-xs font-bold tracking-wider uppercase",
        view.className,
      )}
    >
      <view.Icon
        aria-hidden="true"
        className={cn("size-4", view.spin === true && "animate-spin motion-reduce:animate-none")}
      />
      <span className="max-sm:sr-only">{view.label}</span>
    </p>
  );
}
