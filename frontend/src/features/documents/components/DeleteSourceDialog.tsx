import { Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";

interface DeleteSourceDialogProps {
  name: string;
  pending: boolean;
  onConfirm: () => Promise<void>;
  onClose: () => void;
}

export function DeleteSourceDialog(props: DeleteSourceDialogProps) {
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
    >
      <DialogContent>
        <DialogTitle>Delete source</DialogTitle>
        <DialogDescription className="break-words">
          {props.name} will be deleted from every project that uses it. You cannot restore it.
        </DialogDescription>
        <DialogFooter>
          <Button variant="ghost" onClick={props.onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            loading={props.pending}
            onClick={() => {
              void props.onConfirm();
            }}
          >
            {!props.pending && <Trash2 aria-hidden="true" />}
            Delete source
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
