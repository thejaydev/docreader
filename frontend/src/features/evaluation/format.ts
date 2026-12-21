import type { Run } from "./schemas";

const FAILURES: Record<string, string> = {
  search_unavailable: "The search index was not available.",
  embedding_unavailable: "The embedding model is not installed on the server.",
  model_unavailable: "The answer model stopped or is not running. Check Ollama.",
  graph_empty:
    "No relationships were found in the question set's document, so there was no graph to search.",
  interrupted: "The server stopped during the run.",
  evaluation_failed: "The run failed.",
};

/** A missing score is shown as a dash, never as zero. */
export function formatScore(value: number | undefined): string {
  return value === undefined ? "—" : value.toFixed(2);
}

export function isActive(run: Pick<Run, "state">): boolean {
  return run.state === "queued" || run.state === "running";
}

export function describeFailure(code: string): string {
  return FAILURES[code] ?? "The run failed.";
}

export function formatSeconds(value: number | undefined): string {
  return value === undefined ? "—" : `${value.toFixed(1)} s`;
}

export const RAGAS_METRICS = [
  { name: "context_precision", label: "Context precision" },
  { name: "context_recall", label: "Context recall" },
  { name: "context_entity_recall", label: "Entity recall" },
  { name: "noise_sensitivity", label: "Noise sensitivity (lower is better)" },
  { name: "faithfulness", label: "Faithfulness" },
  { name: "response_relevancy", label: "Response relevancy" },
  { name: "answer_correctness", label: "Correctness" },
] as const;

/** A metric the judge could not score says so; it is never a zero. */
export function formatJudged(value: number | null | undefined): string {
  if (value === null) return "failed";
  return formatScore(value);
}
