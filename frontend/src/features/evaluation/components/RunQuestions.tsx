import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";

import { StepsDisclosure } from "@/components/ui/AgentSteps";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { formatJudged, formatScore, formatSeconds, RAGAS_METRICS } from "../format";
import { useResult, useRun } from "../hooks/useEvaluation";
import type { ResultDetail } from "../schemas";

const RETRIEVAL_COLUMNS = ["Question", "Precision", "Recall", "F1", "MRR", "Found"];
const ANSWER_COLUMNS = ["Cited a source", "Cited the right page", "Time"];

function yesNo(value: boolean | null): string {
  return value === null ? "—" : value ? "yes" : "no";
}

function citedText({ cited_pages: pages, citations_valid: valid }: ResultDetail): string {
  const cited = pages?.length
    ? `Cited ${pages.length === 1 ? "page" : "pages"} ${pages.join(", ")}`
    : "Cited nothing";
  return valid === false ? `${cited}, plus a source that doesn't exist` : cited;
}

function Retrieved({ runId, caseId }: { runId: string; caseId: string }) {
  const result = useResult(runId, caseId);
  if (result.isError && !result.data) {
    return (
      <LoadFailure message="Couldn't load the passages." onRetry={() => void result.refetch()} />
    );
  }
  if (!result.data) return <Skeleton className="h-16 w-full" />;
  const { reference, reference_pages: pages, retrieved } = result.data;
  return (
    <div className="space-y-3 text-sm">
      <p>
        <span className="font-bold">
          {pages.length > 0 ? `Expected (page ${pages.join(", ")}): ` : "Expected a refusal: "}
        </span>
        <span>{reference}</span>
      </p>
      {result.data.answer !== null && (
        <div className="border-2 border-dashed border-foreground p-3">
          <p className="text-xs font-bold uppercase">
            {citedText(result.data)} · {formatSeconds(result.data.seconds ?? undefined)}
          </p>
          <p className="break-words whitespace-pre-wrap">{result.data.answer}</p>
        </div>
      )}
      {result.data.steps.length > 0 && (
        <StepsDisclosure
          steps={result.data.steps}
          title={`Steps (${result.data.steps.length.toString()})`}
        />
      )}
      <ol className="space-y-2">
        {retrieved.map((passage, rank) => (
          <li key={rank} className="border-2 border-foreground p-3">
            <p className="text-xs font-bold uppercase">
              {rank + 1}. Page {passage.page} ·{" "}
              {passage.distance === null ? "read whole" : `distance ${passage.distance.toFixed(2)}`}
              {pages.includes(passage.page) && " · answer page"}
            </p>
            <p className="break-words whitespace-pre-wrap">{passage.text}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function RunQuestions({ runId }: { runId: string }) {
  const run = useRun(runId);
  const [open, setOpen] = useState<string | null>(null);

  if (run.isError && !run.data) {
    return <LoadFailure message="Couldn't load that run." onRetry={() => void run.refetch()} />;
  }
  if (!run.data) return <Skeleton className="h-32 w-full" />;
  if (run.data.cases.length === 0) {
    return <p className="text-sm text-muted-foreground">No questions have been scored yet.</p>;
  }

  const answered = run.data.with_answers;
  const judged = run.data.with_ragas;
  const columns = [
    ...RETRIEVAL_COLUMNS,
    ...(answered ? ANSWER_COLUMNS : []),
    ...(judged ? RAGAS_METRICS.map((metric) => metric.label) : []),
  ];

  return (
    <Table>
      <caption className="sr-only">Questions of the selected run</caption>
      <TableHeader>
        <TableRow>
          {columns.map((column) => (
            <TableHead key={column}>{column}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      {run.data.cases.map((result) => {
        const expanded = open === result.case_id;
        const Icon = expanded ? ChevronDown : ChevronRight;
        return (
          <TableBody key={result.case_id}>
            <TableRow>
              <TableCell>
                <button
                  type="button"
                  aria-expanded={expanded}
                  className="flex min-h-11 items-center gap-2 text-left"
                  onClick={() => {
                    setOpen(expanded ? null : result.case_id);
                  }}
                >
                  <Icon aria-hidden="true" className="size-4 shrink-0" />
                  {result.question}
                </button>
                {result.unanswerable && (
                  <p className="text-xs text-muted-foreground">
                    no answer in document
                    {result.refused !== null &&
                      (result.refused ? " · refused" : " · answered anyway")}
                  </p>
                )}
                {!result.unanswerable && result.refused && (
                  <p className="text-xs text-destructive">refused by mistake</p>
                )}
              </TableCell>
              <TableCell className="tabular-nums">
                {formatScore(result.precision ?? undefined)}
              </TableCell>
              <TableCell className="tabular-nums">
                {formatScore(result.recall ?? undefined)}
              </TableCell>
              <TableCell className="tabular-nums">{formatScore(result.f1 ?? undefined)}</TableCell>
              <TableCell className="tabular-nums">
                {formatScore(result.reciprocal_rank ?? undefined)}
              </TableCell>
              <TableCell>{yesNo(result.hit)}</TableCell>
              {answered && (
                <>
                  <TableCell>{yesNo(result.cited)}</TableCell>
                  <TableCell>{yesNo(result.cited_right_page)}</TableCell>
                  <TableCell className="tabular-nums">
                    {formatSeconds(result.seconds ?? undefined)}
                  </TableCell>
                </>
              )}
              {judged &&
                RAGAS_METRICS.map(({ name }) => (
                  <TableCell key={name} className="tabular-nums">
                    {/* Not judged yet is a dash; the judge giving no score is "failed". */}
                    {formatJudged(result.ragas ? result.ragas[name] : undefined)}
                  </TableCell>
                ))}
            </TableRow>
            {expanded && (
              <TableRow>
                <TableCell colSpan={columns.length}>
                  <Retrieved runId={runId} caseId={result.case_id} />
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        );
      })}
    </Table>
  );
}
