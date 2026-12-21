import * as m from "motion/react-m";
import { CircleCheck, CircleX, RefreshCw, TriangleAlert, Wrench } from "lucide-react";

import { useErrorToast } from "@/components/toast/useErrorToast";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useModels, useReadiness } from "@/features/system";
import { formatClock } from "@/lib/format/dateTime";
import { duration, easing } from "@/lib/motion";
import { cn } from "@/lib/utils";

const MODEL_ROLES = { answer: "Answer", judge: "Judge", embedding: "Embedding" } as const;
const HEADLINES = {
  ready: { text: "Ready to answer questions", Icon: CircleCheck, tone: "" },
  degraded: { text: "Needs attention", Icon: TriangleAlert, tone: "" },
  not_ready: { text: "Not ready", Icon: CircleX, tone: "text-destructive" },
} as const;

function LoadingPlaceholder() {
  return (
    <div role="status" aria-label="Loading service status" className="space-y-3">
      {[150, 120, 180, 140].map((width) => (
        <Skeleton key={width} className="h-5" style={{ width }} />
      ))}
    </div>
  );
}

export function ServiceCard() {
  const readiness = useReadiness();
  const models = useModels();
  useErrorToast(readiness.error ?? models.error, "dashboard-service-error");
  const checking = readiness.isFetching || models.isFetching;
  const failed = (readiness.isError || models.isError) && !checking;

  function checkAgain() {
    if (checking) return;
    void Promise.all([readiness.refetch(), models.refetch()]);
  }
  const refreshing = checking && readiness.data !== undefined;

  let body;
  if (failed) {
    body = (
      <div className="space-y-3">
        <p className="flex items-center gap-2 text-sm font-bold text-destructive">
          <CircleX aria-hidden="true" className="size-4 shrink-0" />
          Couldn't check the service
        </p>
        <p className="text-sm text-muted-foreground">
          Check that the backend is running. Your account details are still correct.
        </p>
        <Button variant="secondary" size="sm" onClick={checkAgain}>
          <RefreshCw aria-hidden="true" />
          Try again
        </Button>
      </div>
    );
  } else if (readiness.data && models.data) {
    const headline = HEADLINES[readiness.data.status];
    const problems = readiness.data.checks.filter((check) => check.status !== "pass");
    body = (
      <m.div
        key={`${readiness.dataUpdatedAt}-${models.dataUpdatedAt}`}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: refreshing ? 0.45 : 1, y: 0 }}
        transition={{ duration: duration.base, ease: easing.enter }}
        className="space-y-4"
      >
        <div className="space-y-1">
          <p className={`flex items-center gap-2 text-sm font-bold ${headline.tone}`}>
            <headline.Icon aria-hidden="true" className="size-4 shrink-0" />
            {headline.text}
          </p>
          <p className="text-xs text-muted-foreground">
            Checked {formatClock(readiness.dataUpdatedAt)}
          </p>
        </div>
        {problems.length > 0 && (
          <ul aria-label="Checks that need attention" className="space-y-2 text-sm">
            {problems.map((check) => (
              <li key={check.name} className="space-y-1">
                <p className="font-bold">
                  {check.name}{" "}
                  <span className="font-normal text-muted-foreground">{check.detail}</span>
                </p>
                {check.remediation != null && (
                  <p className="flex items-start gap-2 text-destructive">
                    <Wrench aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                    {check.remediation}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
        <ul aria-label="Models" className="divide-y divide-foreground/30">
          {models.data.models.map((model) => (
            <li key={model.role} className="flex flex-wrap items-center gap-3 py-2 text-sm">
              <span className="w-24 text-xs font-bold tracking-widest uppercase">
                {MODEL_ROLES[model.role]}
              </span>
              <span className="min-w-0 break-all">{model.name}</span>
              <Badge className="ml-auto" variant={model.ready ? "solid" : "destructive"}>
                {model.ready ? "Ready" : "Missing"}
              </Badge>
            </li>
          ))}
        </ul>
      </m.div>
    );
  } else {
    body = <LoadingPlaceholder />;
  }

  return (
    <Card
      role="region"
      aria-labelledby="dashboard-service-title"
      aria-busy={checking}
      className="h-full"
    >
      <div className="flex items-center justify-between gap-3">
        <CardTitle as="h2" id="dashboard-service-title" className="text-xl">
          Service
        </CardTitle>
        <Button
          variant="secondary"
          size="icon"
          aria-label="Check again"
          title="Check again"
          onClick={checkAgain}
        >
          <RefreshCw
            aria-hidden="true"
            className={cn(checking && "animate-spin motion-reduce:animate-none")}
          />
        </Button>
      </div>
      {body}
    </Card>
  );
}
