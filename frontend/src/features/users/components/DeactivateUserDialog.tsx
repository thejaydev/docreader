import { UserX } from "lucide-react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";

import { reportUserFailure } from "../errors";
import { useUpdateUser } from "../hooks/useUsers";
import type { AdminUser } from "../schemas";

interface DeactivateUserDialogProps {
  user: AdminUser;
  onClose: () => void;
}

export function DeactivateUserDialog({ user, onClose }: DeactivateUserDialogProps) {
  const toasts = useToast();
  const update = useUpdateUser();

  async function deactivate() {
    try {
      await update.mutateAsync({ id: user.id, changes: { is_active: false } });
      toasts.show({
        id: "user-deactivated",
        kind: "success",
        message: `${user.email} was deactivated.`,
      });
      onClose();
    } catch (error) {
      reportUserFailure(error, toasts);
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
        <DialogTitle>Deactivate user</DialogTitle>
        <DialogDescription>
          {user.email} will be signed out everywhere and cannot sign in until you activate the
          account again. Their data is kept.
        </DialogDescription>
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            loading={update.isPending}
            onClick={() => {
              void deactivate();
            }}
          >
            {!update.isPending && <UserX aria-hidden="true" />}
            Deactivate
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
