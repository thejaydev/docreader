import { KeyRound, LogOut } from "lucide-react";
import { useAnimate, useReducedMotion } from "motion/react";
import * as m from "motion/react-m";
import { useEffect, useRef, useState } from "react";
import type { SubmitEvent } from "react";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { PasswordChecklist } from "@/components/ui/password-checklist";
import { PasswordField } from "@/components/ui/TextField";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { fadeUp } from "@/lib/motion";

import {
  changePasswordFormSchema,
  firstMessagePerField,
  serverFieldMessages,
} from "../formSchemas";
import type { FieldMessages } from "../formSchemas";
import { useSignOut } from "../hooks/useSignOut";
import { useSessionManager } from "../session/SessionContext";

const NOTICE_TOAST_ID = "forced-password-change";
const SHAKE_OFFSETS = [0, -8, 8, -6, 6, 0];
const SERVER_FIELDS = { current_password: "current", new_password: "next" };

interface ChangePasswordFormProps {
  forced?: boolean;
  inDialog?: boolean;
  onChanged?: () => void;
}

export function ChangePasswordForm({
  forced = false,
  inDialog = false,
  onChanged,
}: ChangePasswordFormProps) {
  const session = useSessionManager();
  const toasts = useToast();
  const signOut = useSignOut();
  const reduceMotion = useReducedMotion();
  const [scope, animate] = useAnimate<HTMLDivElement>();
  const currentRef = useRef<HTMLInputElement>(null);
  const nextRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<FieldMessages>({});
  const [currentRejected, setCurrentRejected] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!forced) return;
    toasts.show({
      id: NOTICE_TOAST_ID,
      kind: "info",
      sticky: true,
      message: "Your administrator set a temporary password. Choose a new one to continue.",
    });
    return () => {
      toasts.dismiss(NOTICE_TOAST_ID);
    };
  }, [forced, toasts]);

  function focusFirstError(messages: FieldMessages) {
    const target =
      messages.current !== undefined
        ? currentRef
        : messages.next !== undefined
          ? nextRef
          : confirmRef;
    target.current?.focus();
  }

  function handleFailure(error: unknown) {
    if (error instanceof ApiError && error.code === "invalid_current_password") {
      toasts.show({
        id: "password-change-failed",
        kind: "error",
        message: "Your current password is incorrect.",
      });
      setCurrentRejected(true);
      currentRef.current?.focus();
      if (reduceMotion !== true)
        void animate(scope.current, { x: SHAKE_OFFSETS }, { duration: 0.35 });
      return;
    }
    if (error instanceof ApiError) {
      const fromServer = serverFieldMessages(error.fieldErrors, SERVER_FIELDS);
      if (Object.keys(fromServer).length > 0) {
        setErrors(fromServer);
        focusFirstError(fromServer);
        return;
      }
    }
    toasts.show({ id: "password-change-error", kind: "error", ...describeRequestFailure(error) });
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    const parsed = changePasswordFormSchema.safeParse({ current, next, confirm });
    if (!parsed.success) {
      const messages = firstMessagePerField(parsed.error);
      setErrors(messages);
      focusFirstError(messages);
      return;
    }
    setErrors({});
    setCurrentRejected(false);
    setSubmitting(true);
    try {
      await session.changePassword(parsed.data.current, parsed.data.next);
      toasts.show({
        id: "password-changed",
        kind: "success",
        message: "Password changed. Your other devices were signed out.",
      });
      setCurrent("");
      setNext("");
      setConfirm("");
      onChanged?.();
    } catch (error) {
      handleFailure(error);
    } finally {
      setSubmitting(false);
    }
  }

  const form = (
    <form
      noValidate
      aria-busy={submitting}
      onSubmit={(event) => {
        void handleSubmit(event);
      }}
      className="space-y-4"
    >
      {!inDialog && (
        <div className="space-y-1">
          <CardTitle>Choose a new password</CardTitle>
          <CardDescription>
            Enter your temporary password, then choose a new one to continue.
          </CardDescription>
        </div>
      )}
      <PasswordField
        ref={currentRef}
        label={forced ? "Temporary password" : "Current password"}
        name="current-password"
        autoComplete="current-password"
        value={current}
        readOnly={submitting}
        error={errors.current}
        invalid={currentRejected}
        onChange={(event) => {
          setCurrent(event.target.value);
          setCurrentRejected(false);
        }}
      />
      <PasswordField
        ref={nextRef}
        label="New password"
        name="new-password"
        autoComplete="new-password"
        value={next}
        readOnly={submitting}
        error={errors.next}
        onChange={(event) => {
          setNext(event.target.value);
        }}
      />
      <PasswordChecklist value={next} className="-mt-2" />
      <PasswordField
        ref={confirmRef}
        label="Confirm new password"
        name="confirm-password"
        autoComplete="new-password"
        value={confirm}
        readOnly={submitting}
        error={errors.confirm}
        onChange={(event) => {
          setConfirm(event.target.value);
        }}
      />
      <Button type="submit" className="w-full" loading={submitting}>
        {!submitting && <KeyRound aria-hidden="true" />}
        {submitting ? "Saving…" : "Change password"}
      </Button>
      {forced && (
        <div className="flex justify-center">
          <Button
            variant="ghost"
            size="icon"
            aria-label="Sign out"
            title="Sign out"
            onClick={() => {
              void signOut();
            }}
          >
            <LogOut aria-hidden="true" />
          </Button>
        </div>
      )}
    </form>
  );

  if (inDialog) return <div ref={scope}>{form}</div>;
  return (
    <m.div {...fadeUp}>
      <Card ref={scope}>{form}</Card>
    </m.div>
  );
}
