import { Check, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { LoadFailure } from "@/components/ui/LoadFailure";
import { Skeleton } from "@/components/ui/skeleton";

import { useApproveDataset, useDataset, useDeleteCase } from "../hooks/useEvaluation";
import type { Case } from "../schemas";
import { ConfirmDialog } from "./ConfirmDialog";
import { QuestionDialog } from "./QuestionDialog";

type Open =
  { kind: "question"; current: Case | null } | { kind: "remove"; id: string } | { kind: "approve" };

export function SetReview({ datasetId }: { datasetId: string }) {
  const dataset = useDataset(datasetId);
  const remove = useDeleteCase(datasetId);
  const approve = useApproveDataset();
  const [open, setOpen] = useState<Open | null>(null);
  const close = () => {
    setOpen(null);
  };

  if (dataset.isError && !dataset.data) {
    return <LoadFailure message="Couldn't load that set." onRetry={() => void dataset.refetch()} />;
  }
  if (!dataset.data) return <Skeleton className="h-32 w-full" />;
  const { title, cases, approved, page_count: pageCount } = dataset.data;

  return (
    <section aria-labelledby="evaluation-review" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="evaluation-review" className="text-xl font-bold break-words">
          Questions in {title}
        </h2>
        {!approved && (
          <div className="flex flex-wrap gap-3">
            <Button
              variant="secondary"
              onClick={() => {
                setOpen({ kind: "question", current: null });
              }}
            >
              <Plus aria-hidden="true" />
              Add question
            </Button>
            <Button
              disabled={cases.length === 0}
              onClick={() => {
                setOpen({ kind: "approve" });
              }}
            >
              <Check aria-hidden="true" />
              Approve
            </Button>
          </div>
        )}
      </div>
      {cases.length === 0 ? (
        <p className="text-sm text-muted-foreground">No questions yet.</p>
      ) : (
        <ul className="space-y-2">
          {cases.map((item) => (
            <li key={item.id} className="flex gap-3 border-2 border-foreground p-3 text-sm">
              <div className="min-w-0 flex-1 space-y-1">
                <p className="font-bold break-words">{item.question}</p>
                <p className="break-words whitespace-pre-wrap">{item.reference}</p>
                <p className="text-xs text-muted-foreground">
                  {item.id} ·{" "}
                  {item.unanswerable
                    ? "no answer in document"
                    : `page ${item.reference_pages.join(", ")}`}
                </p>
              </div>
              {!approved && (
                <div className="flex shrink-0 items-start gap-1">
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Edit ${item.id}`}
                    title="Edit question"
                    onClick={() => {
                      setOpen({ kind: "question", current: item });
                    }}
                  >
                    <Pencil aria-hidden="true" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${item.id}`}
                    title="Remove question"
                    onClick={() => {
                      setOpen({ kind: "remove", id: item.id });
                    }}
                  >
                    <Trash2 aria-hidden="true" />
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {open?.kind === "question" && (
        <QuestionDialog
          datasetId={datasetId}
          pageCount={pageCount ?? 0}
          current={open.current}
          onClose={close}
        />
      )}
      {open?.kind === "remove" && (
        <ConfirmDialog
          title="Remove question"
          description={`${open.id} will be removed from this set.`}
          action="Remove question"
          destructive
          busy={remove.isPending}
          onConfirm={() => remove.mutateAsync(open.id)}
          onClose={close}
        />
      )}
      {open?.kind === "approve" && (
        <ConfirmDialog
          title="Approve set"
          description="Check every answer and page first. An approved set can't be changed, only deleted."
          action="Approve set"
          busy={approve.isPending}
          onConfirm={() => approve.mutateAsync(datasetId)}
          onClose={close}
        />
      )}
    </section>
  );
}
