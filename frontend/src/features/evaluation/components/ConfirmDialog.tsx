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

interface ConfirmDialogProps {
  title: string;
  description: string;
  action: string;
  destructive?: boolean;
  busy: boolean;
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
}

export function ConfirmDialog(props: ConfirmDialogProps) {
  const toasts = useToast();

  async function confirm() {
    try {
      await props.onConfirm();
      props.onClose();
    } catch (error) {
      toasts.show({
        id: "evaluation-action-failed",
        kind: "error",
        ...describeRequestFailure(error),
      });
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
    >
      <DialogContent>
        <DialogTitle>{props.title}</DialogTitle>
        <DialogDescription className="break-words">{props.description}</DialogDescription>
        <DialogFooter>
          <Button variant="ghost" onClick={props.onClose}>
            Cancel
          </Button>
          <Button
            {...(props.destructive ? { variant: "destructive" as const } : {})}
            loading={props.busy}
            onClick={() => void confirm()}
          >
            {props.action}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
