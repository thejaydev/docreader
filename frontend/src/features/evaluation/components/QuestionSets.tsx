import { Eye, Trash2, Upload } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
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

import { useDatasets, useDeleteDataset } from "../hooks/useEvaluation";
import type { Dataset } from "../schemas";
import { ConfirmDialog } from "./ConfirmDialog";
import { UploadSetDialog } from "./UploadSetDialog";

function stateOf(dataset: Dataset): string {
  if (dataset.builtin) return "built in";
  return dataset.approved ? "approved" : "draft";
}

interface QuestionSetsProps {
  selected: string | null;
  onSelect: (datasetId: string | null) => void;
}

export function QuestionSets({ selected, onSelect }: QuestionSetsProps) {
  const datasets = useDatasets();
  const remove = useDeleteDataset();
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState<Dataset | null>(null);

  return (
    <section aria-labelledby="evaluation-sets" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="evaluation-sets" className="text-xl font-bold">
          Question sets
        </h2>
        <Button
          variant="secondary"
          onClick={() => {
            setUploading(true);
          }}
        >
          <Upload aria-hidden="true" />
          Upload PDF
        </Button>
      </div>
      {datasets.isError && !datasets.data ? (
        <LoadFailure
          message="Couldn't load the question sets."
          onRetry={() => void datasets.refetch()}
        />
      ) : !datasets.data ? (
        <Skeleton className="h-24 w-full" />
      ) : (
        <Table>
          <caption className="sr-only">Question sets</caption>
          <TableHeader>
            <TableRow>
              <TableHead>Set</TableHead>
              <TableHead>Questions</TableHead>
              <TableHead>State</TableHead>
              <TableHead>Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {datasets.data.items.map((item) => (
              <TableRow key={item.id} className={item.id === selected ? "bg-muted" : undefined}>
                <TableCell className="break-words">{item.title}</TableCell>
                <TableCell className="tabular-nums">{item.question_count}</TableCell>
                <TableCell>{stateOf(item)}</TableCell>
                <TableCell>
                  <div className="flex gap-1">
                    <Button
                      variant="ghost"
                      size="icon"
                      aria-label={`Open ${item.title}`}
                      title="Open questions"
                      aria-pressed={item.id === selected}
                      onClick={() => {
                        onSelect(item.id === selected ? null : item.id);
                      }}
                    >
                      <Eye aria-hidden="true" />
                    </Button>
                    {!item.builtin && (
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Delete ${item.title}`}
                        title="Delete set"
                        onClick={() => {
                          setDeleting(item);
                        }}
                      >
                        <Trash2 aria-hidden="true" />
                      </Button>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {uploading && (
        <UploadSetDialog
          onUploaded={onSelect}
          onClose={() => {
            setUploading(false);
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Delete set"
          description={`${deleting.title}, its questions and its PDF will be removed. Past run results are kept.`}
          action="Delete set"
          destructive
          busy={remove.isPending}
          onConfirm={async () => {
            await remove.mutateAsync(deleting.id);
            if (deleting.id === selected) onSelect(null);
          }}
          onClose={() => {
            setDeleting(null);
          }}
        />
      )}
    </section>
  );
}
