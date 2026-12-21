import { Play } from "lucide-react";
import { useState } from "react";
import type { SyntheticEvent } from "react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { CheckboxField } from "@/components/ui/checkbox-field";
import { Label } from "@/components/ui/label";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { NativeSelect } from "@/components/ui/select";
import { StrategySelect } from "@/components/ui/StrategySelect";
import { TextField } from "@/components/ui/TextField";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { toOverlapCharacters } from "@/lib/format/overlap";
import type { Strategy } from "@/lib/strategy";

import { useDatasets, useStartRun } from "../hooks/useEvaluation";

// The same limits the server enforces; here they only save a round trip.
const LIMITS = { chunkSize: [200, 2000], topK: [1, 10] } as const;
const MAX_OVERLAP_PERCENT = 50;
const MAX_JUDGED_CHARACTERS = 8000;

type Errors = Partial<Record<"chunkSize" | "overlap" | "topK", string>>;

function outside(value: number, [min, max]: readonly [number, number]): string | undefined {
  const fits = Number.isInteger(value) && value >= min && value <= max;
  return fits ? undefined : `Use a whole number from ${min} to ${max}.`;
}

function check(chunkSize: number, overlap: number, topK: number): Errors {
  const errors: Errors = {};
  const chunkError = outside(chunkSize, LIMITS.chunkSize);
  if (chunkError) errors.chunkSize = chunkError;
  const overlapError = outside(overlap, [0, MAX_OVERLAP_PERCENT]);
  if (overlapError) errors.overlap = overlapError;
  const topKError = outside(topK, LIMITS.topK);
  if (topKError) errors.topK = topKError;
  return errors;
}

export function RunForm({ onStarted }: { onStarted: (runId: string) => void }) {
  const datasets = useDatasets();
  const start = useStartRun();
  const toasts = useToast();
  const [datasetId, setDatasetId] = useState("");
  const [strategy, setStrategy] = useState<Strategy>("simple");
  const [chunkSize, setChunkSize] = useState("800");
  const [overlap, setOverlap] = useState("15");
  const [topK, setTopK] = useState("4");
  const [withAnswers, setWithAnswers] = useState(false);
  const [withRagas, setWithRagas] = useState(false);
  const [errors, setErrors] = useState<Errors>({});

  if (datasets.isError && !datasets.data) {
    return (
      <LoadFailure
        message="Couldn't load the question sets."
        onRetry={() => void datasets.refetch()}
      />
    );
  }
  const items = (datasets.data?.items ?? []).filter((item) => item.approved);
  const chosen = items.find((item) => item.id === datasetId) ?? items[0];

  async function submit(event: SyntheticEvent) {
    event.preventDefault();
    if (!chosen) return;
    const values = [chunkSize, overlap, topK].map((text) => (text === "" ? NaN : Number(text)));
    const [size = NaN, shared = NaN, k = NaN] = values;
    const found = check(size, shared, k);
    if (withRagas && !found.topK && size * k > MAX_JUDGED_CHARACTERS) {
      found.topK = `For RAGAS, chunk size times top-k may be at most ${MAX_JUDGED_CHARACTERS}.`;
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    try {
      const run = await start.mutateAsync({
        dataset_id: chosen.id,
        chunk_size: size,
        chunk_overlap: toOverlapCharacters(shared, size),
        top_k: k,
        with_answers: withAnswers,
        with_ragas: withRagas,
        strategy,
      });
      onStarted(run.id);
    } catch (error) {
      toasts.show({ id: "run-start-failed", kind: "error", ...describeRequestFailure(error) });
    }
  }

  return (
    <form noValidate onSubmit={(event) => void submit(event)} className="space-y-3">
      <div className="grid items-start gap-3 sm:grid-cols-2 lg:grid-cols-[2fr_2fr_1fr_1fr_1fr_auto]">
        <div className="space-y-2">
          <Label htmlFor="evaluation-set">Question set</Label>
          <NativeSelect
            id="evaluation-set"
            value={chosen?.id ?? ""}
            disabled={datasets.isPending}
            onChange={(event) => {
              setDatasetId(event.target.value);
            }}
          >
            {items.map((item) => (
              <option key={item.id} value={item.id}>
                {item.title}
              </option>
            ))}
          </NativeSelect>
        </div>
        <div className="space-y-2">
          <Label htmlFor="evaluation-strategy">Retrieval strategy</Label>
          <StrategySelect id="evaluation-strategy" value={strategy} onChange={setStrategy} />
        </div>
        <TextField
          label="Chunk size"
          inputMode="numeric"
          value={chunkSize}
          {...(errors.chunkSize ? { error: errors.chunkSize } : {})}
          onChange={(event) => {
            setChunkSize(event.target.value);
          }}
        />
        <TextField
          label="Chunk overlap (%)"
          inputMode="numeric"
          value={overlap}
          {...(errors.overlap ? { error: errors.overlap } : {})}
          onChange={(event) => {
            setOverlap(event.target.value);
          }}
        />
        <TextField
          label="Top-k"
          inputMode="numeric"
          value={topK}
          {...(errors.topK ? { error: errors.topK } : {})}
          onChange={(event) => {
            setTopK(event.target.value);
          }}
        />
        <Button type="submit" className="lg:mt-7" disabled={!chosen || start.isPending}>
          <Play aria-hidden="true" />
          Run
        </Button>
      </div>
      <CheckboxField
        label="Also generate answers and check their citations (slower, needs Ollama)"
        checked={withAnswers}
        onChange={(event) => {
          setWithAnswers(event.target.checked);
          if (!event.target.checked) setWithRagas(false);
        }}
      />
      <CheckboxField
        label="Score with RAGAS (needs the judge model; about 45 s per question)"
        checked={withRagas}
        onChange={(event) => {
          setWithRagas(event.target.checked);
          if (event.target.checked) setWithAnswers(true);
        }}
      />
      {chosen && (
        <p className="text-sm text-muted-foreground">
          {chosen.question_count} questions. {chosen.description}
        </p>
      )}
    </form>
  );
}
