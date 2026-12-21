import { KeyRound } from "lucide-react";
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
import { PasswordChecklist } from "@/components/ui/password-checklist";
import { PasswordField } from "@/components/ui/TextField";
import { firstMessagePerField } from "@/features/auth/formSchemas";
import type { FieldMessages } from "@/features/auth/formSchemas";

import { reportUserFailure } from "../errors";
import { resetPasswordFormSchema } from "../formSchemas";
import { useResetUserPassword } from "../hooks/useUsers";
import type { AdminUser } from "../schemas";

interface ResetPasswordDialogProps {
  user: AdminUser;
  onClose: () => void;
}

export function ResetPasswordDialog({ user, onClose }: ResetPasswordDialogProps) {
  const toasts = useToast();
  const reset = useResetUserPassword();
  const [password, setPassword] = useState("");
  const [mustChangePassword, setMustChangePassword] = useState(true);
  const [errors, setErrors] = useState<FieldMessages>({});

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reset.isPending) return;
    const parsed = resetPasswordFormSchema.safeParse({ password, mustChangePassword });
    if (!parsed.success) {
      setErrors(firstMessagePerField(parsed.error));
      return;
    }
    setErrors({});
    try {
      await reset.mutateAsync({
        id: user.id,
        newPassword: parsed.data.password,
        mustChangePassword: parsed.data.mustChangePassword,
      });
      toasts.show({
        id: "password-reset",
        kind: "success",
        message: `Password reset for ${user.email}. Their devices were signed out.`,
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
        <DialogTitle>Reset password</DialogTitle>
        <DialogDescription>
          Set a new password for {user.email}. They are signed out everywhere.
        </DialogDescription>
        <form
          noValidate
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          className="space-y-4"
        >
          <PasswordField
            label="New password"
            autoComplete="new-password"
            value={password}
            error={errors.password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
          <PasswordChecklist value={password} className="-mt-2" />
          <CheckboxField
            label="Must change password at next sign-in"
            checked={mustChangePassword}
            onChange={(event) => {
              setMustChangePassword(event.target.checked);
            }}
          />
          <DialogFooter>
            <Button variant="ghost" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={reset.isPending}>
              {!reset.isPending && <KeyRound aria-hidden="true" />}
              Reset password
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
