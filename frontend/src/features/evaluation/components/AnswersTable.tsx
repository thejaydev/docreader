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

import { formatScore, formatSeconds } from "../format";
import type { Run } from "../schemas";

const COLUMNS = [
  "Started",
  "Chunk / overlap / top-k",
  "Model",
  "Cited a source",
  "Cited the right page",
  "Time per answer",
  "Answered",
  "Refused when it should",
  "Refused by mistake",
  "Cut-off",
] as const;

function describeCutOff({ max_distance, min_rerank_score }: Run): string {
  if (min_rerank_score !== null) return `rerank ${min_rerank_score.toFixed(2)}`;
  return max_distance === null ? "off" : max_distance.toFixed(2);
}

export function AnswersTable({ runs }: { runs: Run[] }) {
  return (
    <Table>
      <caption className="sr-only">Answers of each run</caption>
      <TableHeader>
        <TableRow>
          {COLUMNS.map((column) => (
            <TableHead key={column}>{column}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {runs.map((run) => (
          <TableRow key={run.id}>
            <TableCell className="whitespace-nowrap">{formatDateTime(run.created_at)}</TableCell>
            <TableCell>
              {run.chunk_size} / {toOverlapPercent(run.chunk_overlap, run.chunk_size)}% /{" "}
              {run.top_k}
            </TableCell>
            <TableCell>{run.answer_model}</TableCell>
            <TableCell className="tabular-nums">{formatScore(run.answers?.cited_rate)}</TableCell>
            <TableCell className="tabular-nums">
              {formatScore(run.answers?.right_page_rate)}
            </TableCell>
            <TableCell className="tabular-nums">
              {formatSeconds(run.answers?.mean_seconds ?? undefined)}
            </TableCell>
            <TableCell className="tabular-nums">{run.answers?.answered ?? 0}</TableCell>
            <TableCell className="tabular-nums">
              {run.refusals
                ? `${run.refusals.refused_correctly} of ${run.refusals.unanswerable}`
                : "—"}
            </TableCell>
            <TableCell className="tabular-nums">
              {run.refusals ? `${run.refusals.wrongly_refused} of ${run.refusals.answerable}` : "—"}
            </TableCell>
            <TableCell className="tabular-nums">{describeCutOff(run)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
