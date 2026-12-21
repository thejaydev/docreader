import { Upload } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useUploadDocument, useUploadLimits } from "../hooks/useDocuments";

type UploadState =
  { status: "waiting" | "uploading" | "added" } | { status: "failed"; reason: string };

interface UploadRow {
  key: number;
  name: string;
  state: UploadState;
}

const LABELS = { waiting: "Waiting", uploading: "Uploading", added: "Added" };
const BYTES_PER_MB = 1024 * 1024;

export function AddSourcesDialog({
  projectId,
  onClose,
}: {
  projectId: string;
  onClose: () => void;
}) {
  const inputId = useId();
  const upload = useUploadDocument(projectId);
  const limits = useUploadLimits();
  const [rows, setRows] = useState<UploadRow[]>([]);
  const busy = rows.some(({ state }) => state.status === "waiting" || state.status === "uploading");

  function setState(key: number, state: UploadState) {
    setRows((current) => current.map((row) => (row.key === key ? { ...row, state } : row)));
  }

  function refusal(file: File): string | null {
    if (!file.name.toLowerCase().endsWith(".pdf")) return "Only PDF files can be added.";
    const maxMb = limits.data?.max_upload_mb;
    if (maxMb !== undefined && file.size > maxMb * BYTES_PER_MB) {
      return `Larger than ${maxMb.toString()} MB.`;
    }
    return null;
  }

  async function addFiles(files: File[]) {
    const queued = files.map((file, index) => {
      const reason = refusal(file);
      const state: UploadState = reason ? { status: "failed", reason } : { status: "waiting" };
      return { file, row: { key: rows.length + index, name: file.name, state } };
    });
    setRows((current) => [...current, ...queued.map(({ row }) => row)]);
    // One at a time, so a large selection does not run into the upload limit at once.
    for (const { file, row } of queued) {
      if (row.state.status === "failed") continue;
      setState(row.key, { status: "uploading" });
      try {
        await upload.mutateAsync(file);
        setState(row.key, { status: "added" });
      } catch (error) {
        const reason =
          error instanceof ApiError ? error.message : describeRequestFailure(error).message;
        setState(row.key, { status: "failed", reason });
      }
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !busy) onClose();
      }}
    >
      <DialogContent>
        <DialogTitle>Add sources</DialogTitle>
        <DialogDescription>
          Text PDFs{limits.data ? `, up to ${limits.data.max_upload_mb.toString()} MB each` : ""}.
        </DialogDescription>
        <label
          htmlFor={inputId}
          onDragOver={(event) => {
            event.preventDefault();
          }}
          onDrop={(event) => {
            event.preventDefault();
            if (!busy) void addFiles([...event.dataTransfer.files]);
          }}
          className="flex cursor-pointer flex-col items-center gap-2 border-2 border-dashed border-foreground p-8 text-center text-sm focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-foreground hover:bg-muted"
        >
          <Upload aria-hidden="true" className="size-6" />
          <span>Drop PDFs here, or choose files</span>
          <input
            id={inputId}
            type="file"
            aria-label="Choose PDF files"
            accept=".pdf,application/pdf"
            multiple
            disabled={busy || limits.isPending}
            className="sr-only"
            onChange={(event) => {
              const files = [...(event.target.files ?? [])];
              event.target.value = "";
              void addFiles(files);
            }}
          />
        </label>
        {rows.length > 0 && (
          <ul aria-live="polite" className="space-y-2 text-sm">
            {rows.map(({ key, name, state }) => (
              <li key={key} className="border-2 border-input p-2">
                <p className="truncate font-bold">{name}</p>
                <p className={state.status === "failed" ? "text-destructive" : ""}>
                  {state.status === "failed" ? state.reason : LABELS[state.status]}
                </p>
              </li>
            ))}
          </ul>
        )}
        <DialogFooter>
          <Button loading={busy} onClick={onClose}>
            Done
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
