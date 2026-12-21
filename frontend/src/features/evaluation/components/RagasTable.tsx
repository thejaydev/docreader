import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatDateTime } from "@/lib/format/dateTime";
import { toOverlapPercent } from "@/lib/format/overlap";

import { formatScore, RAGAS_METRICS } from "../format";
import type { Run } from "../schemas";

/** One row per metric and one column per run, so runs are compared side by side. */
export function RagasTable({ runs }: { runs: Run[] }) {
  return (
    <Table>
      <caption className="sr-only">RAGAS scores of each run</caption>
      <TableHeader>
        <TableRow>
          <TableHead>Metric</TableHead>
          {runs.map((run) => (
            <TableHead key={run.id}>
              {formatDateTime(run.created_at)}
              <br />
              {run.chunk_size} / {toOverlapPercent(run.chunk_overlap, run.chunk_size)}% /{" "}
              {run.top_k}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {RAGAS_METRICS.map(({ name, label }) => (
          <TableRow key={name}>
            <TableCell>{label}</TableCell>
            {runs.map((run) => {
              const metric = run.ragas?.find((item) => item.name === name);
              return (
                <TableCell key={run.id} className="tabular-nums">
                  {formatScore(metric?.mean ?? undefined)}
                  {metric !== undefined && metric.failed > 0 && (
                    <span className="ml-2 text-xs text-destructive">{metric.failed} failed</span>
                  )}
                </TableCell>
              );
            })}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
