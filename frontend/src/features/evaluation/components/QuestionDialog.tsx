import { useId, useState } from "react";
import type { SyntheticEvent } from "react";

import { Button } from "@/components/ui/button";
import { CheckboxField } from "@/components/ui/checkbox-field";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { TextField } from "@/components/ui/TextField";
import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useSaveCase } from "../hooks/useEvaluation";
import type { Case } from "../schemas";

const MAX_LENGTH = 2000;

/** "3, 1" as page numbers, or null if anything in it is not a page of the PDF. */
function parsePages(text: string, pageCount: number): number[] | null {
  const parts = text.split(",").map((part) => part.trim());
  const pages = parts.map((part) => (/^\d+$/.test(part) ? Number(part) : 0));
  return pages.every((page) => page >= 1 && page <= pageCount) ? pages : null;
}

interface QuestionDialogProps {
  datasetId: string;
  pageCount: number;
  current: Case | null;
  onClose: () => void;
}

export function QuestionDialog({ datasetId, pageCount, current, onClose }: QuestionDialogProps) {
  const save = useSaveCase(datasetId, current?.id ?? null);
  const questionId = useId();
  const referenceId = useId();
  const [question, setQuestion] = useState(current?.question ?? "");
  const [reference, setReference] = useState(current?.reference ?? "");
  const [pages, setPages] = useState(current?.reference_pages.join(", ") ?? "");
  const [unanswerable, setUnanswerable] = useState(current?.unanswerable ?? false);
  const [errors, setErrors] = useState<{ pages?: string; form?: string }>({});

  async function submit(event: SyntheticEvent) {
    event.preventDefault();
    const numbers = unanswerable ? [] : parsePages(pages, pageCount);
    if (numbers === null) {
      setErrors({ pages: `Enter page numbers from 1 to ${pageCount}, separated by commas.` });
      return;
    }
    if (question.trim() === "" || reference.trim() === "") {
      setErrors({ form: "Write both the question and its expected answer." });
      return;
    }
    setErrors({});
    try {
      await save.mutateAsync({ question, reference, reference_pages: numbers, unanswerable });
      onClose();
    } catch (failure) {
      setErrors({ form: describeRequestFailure(failure).message });
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent>
        <DialogTitle>{current ? "Edit question" : "Add question"}</DialogTitle>
        <DialogDescription>
          Write the answer as a full sentence, without words like “it” or “they”.
        </DialogDescription>
        <form noValidate onSubmit={(event) => void submit(event)} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor={questionId}>Question</Label>
            <Textarea
              id={questionId}
              value={question}
              maxLength={MAX_LENGTH}
              onChange={(event) => {
                setQuestion(event.target.value);
              }}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor={referenceId}>Expected answer</Label>
            <Textarea
              id={referenceId}
              value={reference}
              maxLength={MAX_LENGTH}
              onChange={(event) => {
                setReference(event.target.value);
              }}
            />
          </div>
          <CheckboxField
            label="The document does not answer this"
            checked={unanswerable}
            onChange={(event) => {
              setUnanswerable(event.target.checked);
            }}
          />
          {!unanswerable && (
            <TextField
              label="Answer pages"
              value={pages}
              {...(errors.pages ? { error: errors.pages } : {})}
              onChange={(event) => {
                setPages(event.target.value);
              }}
            />
          )}
          {errors.form && (
            <p role="alert" className="text-sm font-bold text-destructive">
              {errors.form}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
