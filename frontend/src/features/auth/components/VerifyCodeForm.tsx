import { ArrowLeft, BadgeCheck, Mail } from "lucide-react";
import * as m from "motion/react-m";
import { useRef, useState } from "react";
import type { SubmitEvent } from "react";
import { Link } from "react-router";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { OtpInput } from "@/components/ui/otp-input";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatWait, useCountdown } from "@/lib/hooks/useCountdown";
import { fadeUp } from "@/lib/motion";

import { resendCodeRequest } from "../api";
import { handleRateLimit } from "../rateLimit";
import { useSessionManager } from "../session/SessionContext";

const CODE_LENGTH = 6;
const CODE_PATTERN = /^\d{6}$/;
const SECONDS_PER_MINUTE = 60;

interface VerifyCodeFormProps {
  email: string;
  expiresInSeconds: number;
  resendAfterSeconds: number;
  onBack: () => void;
}

export function VerifyCodeForm({
  email,
  expiresInSeconds,
  resendAfterSeconds,
  onBack,
}: VerifyCodeFormProps) {
  const session = useSessionManager();
  const toasts = useToast();
  const { secondsLeft: resendWait, start: startResendWait } = useCountdown(resendAfterSeconds);
  const { secondsLeft: lockWait, start: startLock } = useCountdown();
  const codeRef = useRef<HTMLInputElement>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | undefined>(undefined);
  const [submitting, setSubmitting] = useState(false);
  const [resending, setResending] = useState(false);
  const locked = lockWait > 0;
  const minutes = Math.max(1, Math.round(expiresInSeconds / SECONDS_PER_MINUTE));

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || locked) return;
    if (!CODE_PATTERN.test(code)) {
      setError(`Enter the ${CODE_LENGTH}-digit code.`);
      codeRef.current?.focus();
      return;
    }
    setError(undefined);
    setSubmitting(true);
    try {
      await session.completeRegistration(email, code);
      toasts.show({
        id: "registered",
        kind: "success",
        message: "Account created. You're signed in.",
      });
    } catch (failure) {
      if (handleRateLimit(failure, toasts, startLock, "verify-rate-limited")) return;
      if (failure instanceof ApiError && failure.code === "invalid_verification_code") {
        setError(failure.message);
        setCode("");
        codeRef.current?.focus();
        return;
      }
      toasts.show({ id: "verify-error", kind: "error", ...describeRequestFailure(failure) });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend() {
    if (resending || resendWait > 0) return;
    setResending(true);
    try {
      const started = await resendCodeRequest(email);
      startResendWait(started.resend_after_seconds);
      toasts.show({
        id: "code-resent",
        kind: "info",
        message: "If a sign-up is waiting for this address, a new code is on its way.",
      });
    } catch (failure) {
      if (!handleRateLimit(failure, toasts, startResendWait, "resend-rate-limited")) {
        toasts.show({ id: "resend-error", kind: "error", ...describeRequestFailure(failure) });
      }
    } finally {
      setResending(false);
    }
  }

  let submitLabel = "Verify and create account";
  if (submitting) submitLabel = "Verifying…";
  else if (locked) submitLabel = `Try again in ${formatWait(lockWait)}`;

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
            <CardTitle>Enter your code</CardTitle>
            <CardDescription>
              We sent a {CODE_LENGTH}-digit code to{" "}
              <strong className="font-bold break-all text-foreground">{email}.</strong> It works for{" "}
              {minutes} {minutes === 1 ? "minute" : "minutes"}.
            </CardDescription>
          </div>
          <OtpInput
            label="Verification code"
            length={CODE_LENGTH}
            value={code}
            readOnly={submitting}
            error={error}
            firstBoxRef={codeRef}
            onChange={setCode}
          />
          <Button type="submit" className="w-full" loading={submitting} disabled={locked}>
            {!submitting && !locked && <BadgeCheck aria-hidden="true" />}
            {submitLabel}
          </Button>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={resendWait > 0}
              loading={resending}
              onClick={() => {
                void handleResend();
              }}
            >
              {!resending && <Mail aria-hidden="true" />}
              {resendWait > 0 ? `New code in ${formatWait(resendWait)}` : "Send a new code"}
            </Button>
            <Button variant="link" size="sm" onClick={onBack}>
              <ArrowLeft aria-hidden="true" />
              Use another email
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            No email? Check your spam folder. If this address already has an account, no code is
            sent:{" "}
            <Link to="/login" className="font-bold text-foreground underline underline-offset-4">
              sign in
            </Link>{" "}
            or{" "}
            <Link
              to="/forgot-password"
              className="font-bold text-foreground underline underline-offset-4"
            >
              reset your password
            </Link>
            .
          </p>
        </form>
      </Card>
    </m.div>
  );
}
