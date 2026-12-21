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
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/select";
import { TextField } from "@/components/ui/TextField";
import { firstMessagePerField } from "@/features/auth/formSchemas";
import type { FieldMessages } from "@/features/auth/formSchemas";

import type { UserChanges } from "../api";
import { reportUserFailure } from "../errors";
import { editUserFormSchema } from "../formSchemas";
import { useUpdateUser } from "../hooks/useUsers";
import type { AdminUser, UserRole } from "../schemas";

interface EditUserDialogProps {
  user: AdminUser;
  onClose: () => void;
}

export function EditUserDialog({ user, onClose }: EditUserDialogProps) {
  const toasts = useToast();
  const update = useUpdateUser();
  const [email, setEmail] = useState(user.email);
  const [role, setRole] = useState<UserRole>(user.role);
  const [errors, setErrors] = useState<FieldMessages>({});
  const changed = email.trim() !== user.email || role !== user.role;

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (update.isPending || !changed) return;
    const parsed = editUserFormSchema.safeParse({ email, role });
    if (!parsed.success) {
      setErrors(firstMessagePerField(parsed.error));
      return;
    }
    setErrors({});
    const changes: UserChanges = {};
    if (parsed.data.email !== user.email) changes.email = parsed.data.email;
    if (parsed.data.role !== user.role) changes.role = parsed.data.role;
    try {
      await update.mutateAsync({ id: user.id, changes });
      toasts.show({
        id: "user-updated",
        kind: "success",
        message: `Saved changes to ${parsed.data.email}.`,
      });
      onClose();
    } catch (error) {
      reportUserFailure(error, toasts, (message) => {
        setErrors({ email: message });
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
        <DialogTitle>Edit user</DialogTitle>
        <DialogDescription>Change the email or role of {user.email}.</DialogDescription>
        <form
          noValidate
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          className="space-y-4"
        >
          <TextField
            label="Email"
            type="email"
            autoComplete="off"
            value={email}
            error={errors.email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
          />
          <div className="space-y-2">
            <Label htmlFor="edit-user-role">Role</Label>
            <NativeSelect
              id="edit-user-role"
              value={role}
              onChange={(event) => {
                setRole(event.target.value === "admin" ? "admin" : "user");
              }}
            >
              <option value="user">User</option>
              <option value="admin">Administrator</option>
            </NativeSelect>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!changed} loading={update.isPending}>
              {!update.isPending && <Save aria-hidden="true" />}
              Save changes
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
