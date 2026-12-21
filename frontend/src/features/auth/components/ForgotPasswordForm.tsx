import { ArrowLeft, MailCheck, Send } from "lucide-react";
import * as m from "motion/react-m";
import { useRef, useState } from "react";
import type { SubmitEvent } from "react";
import { Link } from "react-router";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { TextField } from "@/components/ui/TextField";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatWait, useCountdown } from "@/lib/hooks/useCountdown";
import { fadeUp } from "@/lib/motion";

import { forgotPasswordRequest } from "../api";
import { firstMessagePerField, forgotPasswordFormSchema } from "../formSchemas";
import type { FieldMessages } from "../formSchemas";
import { handleRateLimit } from "../rateLimit";

export function ForgotPasswordForm() {
  const toasts = useToast();
  const { secondsLeft, start: startCountdown } = useCountdown();
  const emailRef = useRef<HTMLInputElement>(null);
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<FieldMessages>({});
  const [submitting, setSubmitting] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const locked = secondsLeft > 0;

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || locked) return;
    const parsed = forgotPasswordFormSchema.safeParse({ email });
    if (!parsed.success) {
      setErrors(firstMessagePerField(parsed.error));
      emailRef.current?.focus();
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      await forgotPasswordRequest(parsed.data.email);
      setSentTo(parsed.data.email);
    } catch (error) {
      if (!handleRateLimit(error, toasts, startCountdown, "forgot-rate-limited")) {
        toasts.show({ id: "forgot-error", kind: "error", ...describeRequestFailure(error) });
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (sentTo !== null) {
    return (
      <m.div {...fadeUp}>
        <Card role="status">
          <MailCheck aria-hidden="true" className="size-8" />
          <CardTitle>Check your email</CardTitle>
          <CardDescription>
            If an account exists for <strong className="text-foreground">{sentTo}</strong>, a reset
            link is on its way. It works once and expires soon.
          </CardDescription>
          <Button asChild variant="secondary" className="self-start">
            <Link to="/login">
              <ArrowLeft aria-hidden="true" />
              Back to sign in
            </Link>
          </Button>
        </Card>
      </m.div>
    );
  }

  let submitLabel = "Send reset link";
  if (submitting) submitLabel = "Sending…";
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
            <CardTitle>Forgot password</CardTitle>
            <CardDescription>
              Enter your email and we'll send you a link to choose a new password.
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
          <Button type="submit" className="w-full" loading={submitting} disabled={locked}>
            {!submitting && !locked && <Send aria-hidden="true" />}
            {submitLabel}
          </Button>
          <Button asChild variant="link">
            <Link to="/login">
              <ArrowLeft aria-hidden="true" />
              Back to sign in
            </Link>
          </Button>
        </form>
      </Card>
    </m.div>
  );
}
