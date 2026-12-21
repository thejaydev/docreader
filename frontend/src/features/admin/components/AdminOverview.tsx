import { useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { STATS_KEY } from "@/lib/api/queryClient";

import { getAdminStats } from "../api";

const TOTALS = [
  { key: "users", label: "Users" },
  { key: "active_users", label: "Active" },
  { key: "admins", label: "Admins" },
  { key: "documents", label: "Documents" },
] as const;

export function AdminOverview() {
  const stats = useQuery({
    // Under the stats key, so creating or deactivating a user refreshes it.
    queryKey: [...STATS_KEY, "admin"],
    queryFn: ({ signal }) => getAdminStats(signal),
  });

  return (
    <div className="space-y-6">
      {stats.isError && !stats.data ? (
        <div role="alert" className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-destructive">Couldn&apos;t load the totals.</p>
          <Button variant="secondary" size="sm" onClick={() => void stats.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {TOTALS.map(({ key, label }) => (
            <li
              key={key}
              className="flex flex-col items-center gap-1 border-2 border-foreground bg-card p-4"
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
      {stats.isPending && <span role="status" aria-label="Loading totals" className="sr-only" />}
    </div>
  );
}
