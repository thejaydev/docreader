import { Trash2 } from "lucide-react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";
import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useDeleteChat } from "../hooks/useChats";
import type { Chat } from "../schemas";

interface DeleteChatDialogProps {
  chat: Chat;
  onClose: () => void;
  onDeleted?: () => void;
}

export function DeleteChatDialog({ chat, onClose, onDeleted }: DeleteChatDialogProps) {
  const toasts = useToast();
  const remove = useDeleteChat(chat);

  async function confirmDelete() {
    try {
      // Awaited directly: the row that opened this may be gone once the list refreshes.
      await remove.mutateAsync();
      toasts.show({ id: "chat-deleted", kind: "success", message: `Deleted ${chat.title}.` });
      onClose();
      onDeleted?.();
    } catch (error) {
      toasts.show({
        id: "chat-delete-failed",
        kind: "error",
        ...describeRequestFailure(error),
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
        <DialogTitle>Delete chat</DialogTitle>
        <DialogDescription className="break-words">
          {chat.title} will be removed. You cannot restore it.
        </DialogDescription>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            loading={remove.isPending}
            onClick={() => {
              void confirmDelete();
            }}
          >
            {!remove.isPending && <Trash2 aria-hidden="true" />}
            Delete chat
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
