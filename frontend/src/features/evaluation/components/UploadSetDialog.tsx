import { useState } from "react";
import type { SyntheticEvent } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";
import { TextField } from "@/components/ui/TextField";
import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useUploadDataset } from "../hooks/useEvaluation";

interface UploadSetDialogProps {
  onUploaded: (datasetId: string) => void;
  onClose: () => void;
}

export function UploadSetDialog({ onUploaded, onClose }: UploadSetDialogProps) {
  const upload = useUploadDataset();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string>();

  async function submit(event: SyntheticEvent) {
    event.preventDefault();
    if (file === null) {
      setError("Choose a PDF file.");
      return;
    }
    setError(undefined);
    try {
      const created = await upload.mutateAsync({ file, title });
      onUploaded(created.id);
      onClose();
    } catch (failure) {
      setError(describeRequestFailure(failure).message);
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
        <DialogTitle>Upload PDF</DialogTitle>
        <DialogDescription>
          A PDF with selectable text. You add and approve its questions before it can be run.
        </DialogDescription>
        <form noValidate onSubmit={(event) => void submit(event)} className="space-y-4">
          <TextField
            label="PDF file"
            type="file"
            accept=".pdf,application/pdf"
            {...(error ? { error } : {})}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setError(undefined);
            }}
          />
          <TextField
            label="Title (optional)"
            value={title}
            maxLength={120}
            onChange={(event) => {
              setTitle(event.target.value);
            }}
          />
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={upload.isPending}>
              Upload
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
