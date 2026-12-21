import { useSearchParams } from "react-router";
import { z } from "zod";

import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";

import { useRuns } from "../hooks/useEvaluation";
import { AnswersTable } from "./AnswersTable";
import { QuestionSets } from "./QuestionSets";
import { RagasTable } from "./RagasTable";
import { RunForm } from "./RunForm";
import { RunQuestions } from "./RunQuestions";
import { RunsTable } from "./RunsTable";
import { SetReview } from "./SetReview";

export function EvaluationPage() {
  const runs = useRuns();
  const [params, setParams] = useSearchParams();
  const fromAddress = z.uuid().safeParse(params.get("run"));
  // Until one is chosen, the newest run's questions are shown.
  const selected = fromAddress.success ? fromAddress.data : (runs.data?.items[0]?.id ?? null);

  const answered = runs.data?.items.filter((run) => run.with_answers) ?? [];

  const judged = runs.data?.items.filter((run) => run.ragas !== null) ?? [];

  const setFromAddress = params.get("set");
  const openSet =
    setFromAddress !== null && /^[a-z0-9-]{1,64}$/.test(setFromAddress) ? setFromAddress : null;

  function choose(name: "run" | "set", value: string | null) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value === null) next.delete(name);
      else next.set(name, value);
      return next;
    });
  }

  function select(runId: string) {
    choose("run", runId);
  }

  return (
    <div className="space-y-8">
      <QuestionSets
        selected={openSet}
        onSelect={(datasetId) => {
          choose("set", datasetId);
        }}
      />
      {/* Keyed so an open dialog never carries over to another set. */}
      {openSet && <SetReview key={openSet} datasetId={openSet} />}
      <RunForm onStarted={select} />
      <section aria-labelledby="evaluation-runs" className="space-y-3">
        <h2 id="evaluation-runs" className="text-xl font-bold">
          Retrieval runs
        </h2>
        {runs.isError && !runs.data ? (
          <LoadFailure message="Couldn't load the runs." onRetry={() => void runs.refetch()} />
        ) : !runs.data ? (
          <Skeleton className="h-24 w-full" />
        ) : runs.data.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">No runs yet.</p>
        ) : (
          <RunsTable runs={runs.data.items} selected={selected} onSelect={select} />
        )}
      </section>
      <section aria-labelledby="evaluation-answers" className="space-y-3">
        <h2 id="evaluation-answers" className="text-xl font-bold">
          Generated answers
        </h2>
        {answered.length > 0 ? (
          <AnswersTable runs={answered} />
        ) : (
          <p className="text-sm text-muted-foreground">
            No answers yet. Tick “Also generate answers” above, then press Run.
          </p>
        )}
      </section>
      <section aria-labelledby="evaluation-ragas" className="space-y-3">
        <h2 id="evaluation-ragas" className="text-xl font-bold">
          RAGAS scores
        </h2>
        {judged.length > 0 ? (
          <>
            <RagasTable runs={judged} />
            <p className="text-sm text-muted-foreground">
              Judged by a local model, which can be wrong. Read the answers before trusting a score.
            </p>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            No scores yet. Tick “Score with RAGAS” above, then press Run.
          </p>
        )}
      </section>
      {selected && (
        <section aria-labelledby="evaluation-questions" className="space-y-3">
          <h2 id="evaluation-questions" className="text-xl font-bold">
            Questions
          </h2>
          {/* Keyed so an open question never carries over to another run. */}
          <RunQuestions key={selected} runId={selected} />
        </section>
      )}
    </div>
  );
}
