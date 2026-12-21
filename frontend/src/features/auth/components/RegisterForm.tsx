import { Mail } from "lucide-react";
import * as m from "motion/react-m";
import { useRef, useState } from "react";
import type { SubmitEvent } from "react";
import { Link } from "react-router";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { PasswordChecklist } from "@/components/ui/password-checklist";
import { PasswordField, TextField } from "@/components/ui/TextField";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatWait, useCountdown } from "@/lib/hooks/useCountdown";
import { fadeUp } from "@/lib/motion";

import { registerRequest } from "../api";
import { firstMessagePerField, registerFormSchema, serverFieldMessages } from "../formSchemas";
import type { RegistrationStarted } from "../schemas";
import type { FieldMessages } from "../formSchemas";
import { handleRateLimit } from "../rateLimit";
import { VerifyCodeForm } from "./VerifyCodeForm";

const SERVER_FIELDS = { email: "email", password: "password" };

interface Pending {
  email: string;
  started: RegistrationStarted;
}

export function RegisterForm() {
  const toasts = useToast();
  const { secondsLeft, start: startCountdown } = useCountdown();
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<FieldMessages>({});
  const [submitting, setSubmitting] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const locked = secondsLeft > 0;

  function focusFirstError(messages: FieldMessages) {
    const target =
      messages.email !== undefined
        ? emailRef
        : messages.password !== undefined
          ? passwordRef
          : confirmRef;
    target.current?.focus();
  }

  function handleFailure(error: unknown) {
    if (handleRateLimit(error, toasts, startCountdown, "register-rate-limited")) return;
    if (error instanceof ApiError) {
      const fromServer = serverFieldMessages(error.fieldErrors, SERVER_FIELDS);
      if (Object.keys(fromServer).length > 0) {
        setErrors(fromServer);
        focusFirstError(fromServer);
        return;
      }
    }
    toasts.show({ id: "register-error", kind: "error", ...describeRequestFailure(error) });
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || locked) return;
    const parsed = registerFormSchema.safeParse({ email, password, confirm });
    if (!parsed.success) {
      const messages = firstMessagePerField(parsed.error);
      setErrors(messages);
      focusFirstError(messages);
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      const started = await registerRequest(parsed.data.email, parsed.data.password);
      setPending({ email: parsed.data.email, started });
    } catch (error) {
      handleFailure(error);
    } finally {
      setSubmitting(false);
    }
  }

  if (pending !== null) {
    return (
      <VerifyCodeForm
        email={pending.email}
        expiresInSeconds={pending.started.expires_in_seconds}
        resendAfterSeconds={pending.started.resend_after_seconds}
        onBack={() => {
          setPending(null);
          setConfirm("");
        }}
      />
    );
  }

  let submitLabel = "Continue";
  if (submitting) submitLabel = "Sending code…";
  else if (locked) submitLabel = `Try again in ${formatWait(secondsLeft)}`;

  return (
    <m.div {...fadeUp}>
      <Card>
        <form
          noValidate
          aria-busy={submitting}
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          className="space-y-4"
        >
          <div className="space-y-1">
            <CardTitle>Create account</CardTitle>
            <CardDescription>
              Choose an email and a password. We'll email you a code to confirm it's yours.
            </CardDescription>
          </div>
          <TextField
            ref={emailRef}
            label="Email"
            name="email"
            type="email"
            inputMode="email"
            autoComplete="username"
            value={email}
            readOnly={submitting}
            error={errors.email}
            onChange={(event) => {
              setEmail(event.target.value);
            }}
          />
          <PasswordField
            ref={passwordRef}
            label="Password"
            name="new-password"
            autoComplete="new-password"
            value={password}
            readOnly={submitting}
            error={errors.password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
          />
          <PasswordChecklist value={password} className="-mt-2" />
          <PasswordField
            ref={confirmRef}
            label="Confirm password"
            name="confirm-password"
            autoComplete="new-password"
            value={confirm}
            readOnly={submitting}
            error={errors.confirm}
            onChange={(event) => {
              setConfirm(event.target.value);
            }}
          />
          <Button type="submit" className="w-full" loading={submitting} disabled={locked}>
            {!submitting && !locked && <Mail aria-hidden="true" />}
            {submitLabel}
          </Button>
          <p className="text-sm text-muted-foreground">
            Already have an account?{" "}
            <Link to="/login" className="font-bold text-foreground underline underline-offset-4">
              Sign in
            </Link>
          </p>
        </form>
      </Card>
    </m.div>
  );
}
