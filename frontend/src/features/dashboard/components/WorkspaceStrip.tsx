import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { STATS_KEY } from "@/lib/api/queryClient";

import { getStats } from "../api";

const COUNTS = [
  { key: "projects", label: "Projects" },
  { key: "documents", label: "Documents" },
  { key: "chat_sessions", label: "Chat sessions" },
] as const;

export function WorkspaceStrip() {
  const stats = useQuery({ queryKey: STATS_KEY, queryFn: ({ signal }) => getStats(signal) });

  return (
    <Card role="region" aria-labelledby="dashboard-workspace-title" className="shadow-none">
      <CardTitle as="h2" id="dashboard-workspace-title" className="text-xl">
        Your workspace
      </CardTitle>
      {stats.isError && !stats.data ? (
        <div role="alert" className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-destructive">Couldn&apos;t load your counts.</p>
          <Button variant="secondary" size="sm" onClick={() => void stats.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-3">
          {COUNTS.map(({ key, label }) => (
            <li
              key={key}
              className="flex flex-col items-center gap-1 border-2 border-foreground p-4"
            >
              {stats.data ? (
                <span className="text-4xl font-bold tabular-nums">{stats.data[key]}</span>
              ) : (
                <Skeleton className="h-10 w-14" />
              )}
              <span className="text-xs text-muted-foreground uppercase">{label}</span>
            </li>
          ))}
        </ul>
      )}
      {stats.isPending && (
        <span role="status" aria-label="Loading your counts" className="sr-only" />
      )}
    </Card>
  );
}
