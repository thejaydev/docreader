import { UserPlus } from "lucide-react";
import { useState } from "react";
import type { SubmitEvent } from "react";

import { useToast } from "@/components/toast/toast";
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
import { NativeSelect } from "@/components/ui/select";
import { PasswordChecklist } from "@/components/ui/password-checklist";
import { PasswordField, TextField } from "@/components/ui/TextField";
import { firstMessagePerField } from "@/features/auth/formSchemas";
import type { FieldMessages } from "@/features/auth/formSchemas";

import { reportUserFailure } from "../errors";
import { createUserFormSchema } from "../formSchemas";
import { useCreateUser } from "../hooks/useUsers";
import type { UserRole } from "../schemas";

export function CreateUserDialog({ onClose }: { onClose: () => void }) {
  const toasts = useToast();
  const create = useCreateUser();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("user");
  const [mustChangePassword, setMustChangePassword] = useState(true);
  const [errors, setErrors] = useState<FieldMessages>({});

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (create.isPending) return;
    const parsed = createUserFormSchema.safeParse({ email, password, role, mustChangePassword });
    if (!parsed.success) {
      setErrors(firstMessagePerField(parsed.error));
      return;
    }
    setErrors({});
    try {
      await create.mutateAsync(parsed.data);
      toasts.show({
        id: "user-created",
        kind: "success",
        message: `Account created for ${parsed.data.email}.`,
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
        <DialogTitle>New user</DialogTitle>
        <DialogDescription>
          The user signs in with this password and is asked to choose their own.
        </DialogDescription>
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
          <PasswordField
            label="Temporary password"
            autoComplete="new-password"
            value={password}
            error={errors.password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
          <PasswordChecklist value={password} className="-mt-2" />
          <div className="space-y-2">
            <Label htmlFor="new-user-role">Role</Label>
            <NativeSelect
              id="new-user-role"
              value={role}
              onChange={(event) => {
                setRole(event.target.value === "admin" ? "admin" : "user");
              }}
            >
              <option value="user">User</option>
              <option value="admin">Administrator</option>
            </NativeSelect>
          </div>
          <CheckboxField
            label="Must change password at first sign-in"
            checked={mustChangePassword}
            onChange={(event) => {
              setMustChangePassword(event.target.checked);
            }}
          />
          <DialogFooter>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending}>
              {!create.isPending && <UserPlus aria-hidden="true" />}
              Create user
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
