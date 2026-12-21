import { Save } from "lucide-react";
import { useState } from "react";
import type { SubmitEvent } from "react";

import { useToast } from "@/components/toast/toast";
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

import { useRenameChat } from "../hooks/useChats";
import type { Chat } from "../schemas";

const MAX_TITLE_LENGTH = 200;

export function RenameChatDialog({ chat, onClose }: { chat: Chat; onClose: () => void }) {
  const toasts = useToast();
  const rename = useRenameChat(chat);
  const [title, setTitle] = useState(chat.title);
  const [error, setError] = useState<string>();

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (rename.isPending) return;
    const next = title.trim();
    setError(next === "" ? "Enter a title." : undefined);
    if (next === "") return;
    try {
      if (next !== chat.title) await rename.mutateAsync(next);
      onClose();
    } catch (failure) {
      toasts.show({
        id: "chat-rename-failed",
        kind: "error",
        ...describeRequestFailure(failure),
      });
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
        <DialogTitle>Rename chat</DialogTitle>
        <DialogDescription>Give this chat a title you will recognise.</DialogDescription>
        <form
          noValidate
          className="space-y-4"
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
        >
          <TextField
            label="Title"
            autoComplete="off"
            maxLength={MAX_TITLE_LENGTH}
            value={title}
            error={error}
            onChange={(event) => {
              setTitle(event.target.value);
            }}
          />
          <DialogFooter>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={rename.isPending}>
              {!rename.isPending && <Save aria-hidden="true" />}
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
