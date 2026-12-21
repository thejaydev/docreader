import { CircleCheck, CircleX, RefreshCw, TriangleAlert, Wrench } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { useErrorToast } from "@/components/toast/useErrorToast";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

import { useConfig, useModels, useReadiness } from "../hooks/useSystem";
import type { AppConfig, HealthCheck } from "../schemas";

const CHECK_ICONS: Record<HealthCheck["status"], LucideIcon> = {
  pass: CircleCheck,
  warn: TriangleAlert,
  fail: CircleX,
};

const MODEL_ROLES = { answer: "Answer", judge: "Judge", embedding: "Embedding" } as const;

function configRows(config: AppConfig): [string, string][] {
  return [
    ["Environment", config.app_env],
    ["Answer model", config.answer_model],
    ["Judge model", config.judge_model],
    ["Embedding model", config.embedding_model],
    ["Embedding device", config.embedding_device],
    ["Largest request", `${config.max_request_bytes.toLocaleString("en-US")} bytes`],
    ["Ollama timeout", `${config.ollama_timeout_seconds} s`],
  ];
}

function SectionSkeleton() {
  return (
    <div className="space-y-3">
      <Skeleton className="h-5 w-2/3" />
      <Skeleton className="h-5 w-1/2" />
      <Skeleton className="h-5 w-3/4" />
    </div>
  );
}

function SectionFailed({ what }: { what: string }) {
  return (
    <p className="flex items-center gap-2 text-sm font-bold text-destructive">
      <CircleX aria-hidden="true" className="size-4 shrink-0" />
      Couldn't load {what}.
    </p>
  );
}

interface SectionProps {
  title: string;
  state: "pending" | "failed" | "ready";
  what: string;
  children: ReactNode;
}

function Section({ title, state, what, children }: SectionProps) {
  return (
    <Card>
      <CardTitle as="h2" className="text-xl">
        {title}
      </CardTitle>
      {state === "pending" && <SectionSkeleton />}
      {state === "failed" && <SectionFailed what={what} />}
      {state === "ready" && children}
    </Card>
  );
}

function stateOf(query: { isPending: boolean; isError: boolean; isFetching: boolean }) {
  if (query.isPending || (query.isError && query.isFetching)) return "pending";
  return query.isError ? "failed" : "ready";
}

export function SystemStatus() {
  const readiness = useReadiness();
  const models = useModels();
  const config = useConfig();
  useErrorToast(readiness.error, "system-readiness-error");
  useErrorToast(models.error, "system-models-error");
  useErrorToast(config.error, "system-config-error");
  const refreshing = readiness.isFetching || models.isFetching || config.isFetching;

  function runAgain() {
    void Promise.all([readiness.refetch(), models.refetch(), config.refetch()]);
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-end gap-4">
        <Button
          variant="secondary"
          size="icon"
          aria-label="Run checks again"
          title="Run checks again"
          loading={refreshing}
          onClick={runAgain}
        >
          {!refreshing && <RefreshCw aria-hidden="true" />}
        </Button>
      </div>
      {refreshing && !readiness.isSuccess && (
        <div role="status" aria-label="Loading system status" className="sr-only" />
      )}

      <Section title="Readiness" what="the readiness checks" state={stateOf(readiness)}>
        {readiness.data && (
          <ul aria-label="Readiness checks" className="divide-y divide-foreground/30">
            {readiness.data.checks.map((check) => {
              const Icon = CHECK_ICONS[check.status];
              return (
                <li key={check.name} className="flex flex-wrap items-start gap-x-3 gap-y-1 py-2">
                  <Icon
                    aria-label={check.status}
                    className={`mt-0.5 size-4 shrink-0 ${check.status === "fail" ? "text-destructive" : ""}`}
                  />
                  <span className="font-bold">{check.name}</span>
                  <span className="ml-auto text-muted-foreground">{check.detail}</span>
                  {check.remediation != null && (
                    <p className="flex w-full items-start gap-2 text-sm text-destructive">
                      <Wrench aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                      {check.remediation}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Section>

      <Section title="Models" what="the models" state={stateOf(models)}>
        {models.data && (
          <ul aria-label="Models" className="divide-y divide-foreground/30">
            {models.data.models.map((model) => (
              <li key={model.role} className="flex flex-wrap items-center gap-3 py-2">
                <span className="w-28 text-xs font-bold tracking-widest uppercase">
                  {MODEL_ROLES[model.role]}
                </span>
                <span>{model.name}</span>
                <Badge className="ml-auto" variant={model.ready ? "solid" : "destructive"}>
                  {model.ready ? "Ready" : "Missing"}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Settings" what="the settings" state={stateOf(config)}>
        {config.data && (
          <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-sm">
            {configRows(config.data).map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-xs font-bold tracking-widest uppercase">{label}</dt>
                <dd className="break-all">{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </Section>
    </div>
  );
}
