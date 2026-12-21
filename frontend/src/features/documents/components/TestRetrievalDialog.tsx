import { Search } from "lucide-react";
import { useState } from "react";

import { StepList } from "@/components/ui/AgentSteps";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { StrategySelect } from "@/components/ui/StrategySelect";
import { TextField } from "@/components/ui/TextField";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import type { Strategy } from "@/lib/strategy";

import { useSearchProject } from "../hooks/useDocuments";

const MAX_QUERY_LENGTH = 1000;

function describeRank(rank: number | null): string {
  return rank === null ? "not found" : `#${rank.toString()}`;
}

/** Shows which chunks a question would find. No answer is written. */
export function TestRetrievalDialog({
  projectId,
  defaultStrategy,
  onClose,
}: {
  projectId: string;
  defaultStrategy: Strategy;
  onClose: () => void;
}) {
  const search = useSearchProject(projectId);
  const [query, setQuery] = useState("");
  const [strategy, setStrategy] = useState(defaultStrategy);
  const results = search.data?.results;
  const steps = search.data?.steps ?? [];

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent className="max-w-2xl">
        <DialogTitle>Test retrieval</DialogTitle>
        <DialogDescription>
          The chunks a question finds. A lower distance is a closer match.
        </DialogDescription>
        <form
          noValidate
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (query.trim() !== "" && !search.isPending)
              search.mutate({ query: query.trim(), strategy });
          }}
        >
          <TextField
            label="Question"
            autoComplete="off"
            maxLength={MAX_QUERY_LENGTH}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
            }}
          />
          <StrategySelect value={strategy} onChange={setStrategy} />
          <Button type="submit" disabled={query.trim() === ""} loading={search.isPending}>
            {!search.isPending && <Search aria-hidden="true" />}
            Search
          </Button>
        </form>
        <div aria-live="polite" className="space-y-3">
          {search.isError && (
            <p className="text-sm text-destructive">
              {describeRequestFailure(search.error).message}
            </p>
          )}
          {steps.length > 0 && <StepList steps={steps} label="What the agent did" />}
          {results?.length === 0 && (
            <p className="text-sm">No matching chunks. Add a source and wait until it is ready.</p>
          )}
          {results?.map((hit, index) => (
            // Results never reorder, and two chunks of one page share every other field.
            <article key={index} className="space-y-1 border-2 border-input p-3">
              <p className="text-xs font-bold break-words">
                {`${hit.document_name} · page ${hit.page.toString()}`}
                {hit.distance === null
                  ? " · read whole"
                  : ` · distance ${hit.distance.toFixed(3)} · meaning ${describeRank(hit.semantic_rank)} · keyword ${describeRank(hit.keyword_rank)}`}
                {hit.rerank_score !== null && ` · rerank ${hit.rerank_score.toFixed(2)}`}
              </p>
              <p className="text-sm break-words whitespace-pre-wrap">{hit.text}</p>
            </article>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
