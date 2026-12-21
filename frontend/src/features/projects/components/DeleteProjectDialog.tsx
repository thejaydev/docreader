import { Trash2 } from "lucide-react";
import { useMatch, useNavigate } from "react-router";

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

import { useDeleteProject } from "../hooks/useProjects";
import type { Project } from "../schemas";

export function DeleteProjectDialog({
  project,
  onClose,
}: {
  project: Project;
  onClose: () => void;
}) {
  const toasts = useToast();
  const navigate = useNavigate();
  const remove = useDeleteProject(project.id);
  const isOpen = useMatch(`/projects/${project.id}/*`) !== null;

  async function confirmDelete() {
    try {
      await remove.mutateAsync();
      toasts.show({ id: "project-deleted", kind: "success", message: `Deleted ${project.name}.` });
      onClose();
      // Only leave the page if it is the one that was just deleted.
      if (isOpen) await navigate("/", { replace: true });
    } catch (error) {
      toasts.show({
        id: "project-delete-failed",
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
        <DialogTitle>Delete project</DialogTitle>
        <DialogDescription className="break-words">
          {project.name} and its settings will be removed. You cannot restore it.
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
            Delete project
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
