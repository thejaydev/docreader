import { X } from "lucide-react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatDateTime } from "@/lib/format/dateTime";
import { toOverlapPercent } from "@/lib/format/overlap";
import { STRATEGY_LABELS } from "@/lib/strategy";

import { describeFailure, formatScore, isActive } from "../format";
import { useCancelRun } from "../hooks/useEvaluation";
import type { Run } from "../schemas";

const COLUMNS = [
  "Started",
  "Strategy",
  "Chunk / overlap / top-k",
  "Precision",
  "Recall",
  "F1",
  "Hit rate",
  "MRR",
  "Avg steps",
  "State",
] as const;

interface RunsTableProps {
  runs: Run[];
  selected: string | null;
  onSelect: (runId: string) => void;
}

function describeState(run: Run): string {
  if (run.state !== "running") return run.state;
  const judging = run.with_ragas && run.completed_cases === run.total_cases;
  return judging
    ? `judging ${run.judged_cases} of ${run.total_cases}`
    : `running ${run.completed_cases} of ${run.total_cases}`;
}

export function RunsTable({ runs, selected, onSelect }: RunsTableProps) {
  const cancel = useCancelRun();
  const toasts = useToast();

  async function stop(runId: string) {
    try {
      await cancel.mutateAsync(runId);
    } catch (error) {
      toasts.show({ id: "run-cancel-failed", kind: "error", ...describeRequestFailure(error) });
    }
  }

  return (
    <Table>
      <caption className="sr-only">Evaluation runs</caption>
      <TableHeader>
        <TableRow>
          {COLUMNS.map((column) => (
            <TableHead key={column}>{column}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {runs.map((run) => (
          <TableRow key={run.id} className={run.id === selected ? "bg-muted" : undefined}>
            <TableCell className="whitespace-nowrap">{formatDateTime(run.created_at)}</TableCell>
            <TableCell className="whitespace-nowrap">{STRATEGY_LABELS[run.strategy]}</TableCell>
            <TableCell>
              <Button
                variant="ghost"
                size="sm"
                aria-pressed={run.id === selected}
                onClick={() => {
                  onSelect(run.id);
                }}
              >
                {run.chunk_size} / {toOverlapPercent(run.chunk_overlap, run.chunk_size)}% /{" "}
                {run.top_k}
              </Button>
            </TableCell>
            {(["precision", "recall", "f1", "hit_rate", "mrr"] as const).map((name) => (
              <TableCell key={name} className="tabular-nums">
                {formatScore(run.scores?.[name])}
              </TableCell>
            ))}
            <TableCell className="tabular-nums">{run.mean_steps?.toFixed(1) ?? "—"}</TableCell>
            <TableCell>
              <div className="flex flex-wrap items-center gap-2">
                <span aria-live="polite">{describeState(run)}</span>
                {isActive(run) && (
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label="Cancel run"
                    title="Cancel run"
                    disabled={cancel.isPending}
                    onClick={() => void stop(run.id)}
                  >
                    <X aria-hidden="true" />
                  </Button>
                )}
              </div>
              {run.error_code && (
                <p className="text-xs text-destructive">{describeFailure(run.error_code)}</p>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
