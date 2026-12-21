import { ArrowLeft, KeyRound, LinkIcon } from "lucide-react";
import * as m from "motion/react-m";
import { useEffect, useRef, useState } from "react";
import type { SubmitEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { PasswordChecklist } from "@/components/ui/password-checklist";
import { PasswordField } from "@/components/ui/TextField";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatWait, useCountdown } from "@/lib/hooks/useCountdown";
import { fadeUp } from "@/lib/motion";

import { resetPasswordRequest } from "../api";
import { firstMessagePerField, resetPasswordFormSchema } from "../formSchemas";
import type { FieldMessages } from "../formSchemas";
import { handleRateLimit } from "../rateLimit";
import { useSessionState, useSessionManager } from "../session/SessionContext";

const TOKEN_PATTERN = /^[A-Za-z0-9_-]{20,200}$/;

function readToken(hash: string): string | null {
  const token = new URLSearchParams(hash.replace(/^#/, "")).get("token");
  return token !== null && TOKEN_PATTERN.test(token) ? token : null;
}

function LinkProblem() {
  return (
    <m.div {...fadeUp}>
      <Card role="alert">
        <LinkIcon aria-hidden="true" className="size-8" />
        <CardTitle>Link not valid</CardTitle>
        <CardDescription>
          This reset link is invalid, has already been used, or has expired. Request a new one.
        </CardDescription>
        <Button asChild className="self-start">
          <Link to="/forgot-password">
            <KeyRound aria-hidden="true" />
            Request a new link
          </Link>
        </Button>
        <Button asChild variant="link" className="self-start">
          <Link to="/login">
            <ArrowLeft aria-hidden="true" />
            Back to sign in
          </Link>
        </Button>
      </Card>
    </m.div>
  );
}

export function ResetPasswordForm() {
  const toasts = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const session = useSessionManager();
  const sessionState = useSessionState();
  const { secondsLeft, start: startCountdown } = useCountdown();
  const passwordRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);
  const [token, setToken] = useState(() => readToken(location.hash));
  const tokenInAddress = readToken(location.hash);
  if (tokenInAddress !== null && tokenInAddress !== token) setToken(tokenInAddress);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<FieldMessages>({});
  const [submitting, setSubmitting] = useState(false);
  const locked = secondsLeft > 0;

  useEffect(() => {
    if (location.hash !== "") {
      void navigate({ pathname: location.pathname, search: location.search }, { replace: true });
    }
  }, [location.hash, location.pathname, location.search, navigate]);

  if (token === null) return <LinkProblem />;

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || locked || token === null) return;
    const parsed = resetPasswordFormSchema.safeParse({ password, confirm });
    if (!parsed.success) {
      const messages = firstMessagePerField(parsed.error);
      setErrors(messages);
      (messages.password === undefined ? confirmRef : passwordRef).current?.focus();
      return;
    }
    setErrors({});
    setSubmitting(true);
    try {
      await resetPasswordRequest(token, parsed.data.password);
      if (sessionState.status === "signed_in") await session.logout();
      toasts.show({
        id: "password-reset-done",
        kind: "success",
        message: "Password reset. Sign in with your new password.",
      });
      void navigate("/login", { replace: true });
    } catch (error) {
      if (handleRateLimit(error, toasts, startCountdown, "reset-rate-limited")) return;
      if (error instanceof ApiError && error.code === "invalid_reset_token") {
        toasts.show({ id: "reset-invalid", kind: "error", message: error.message });
        setToken(null);
        return;
      }
      toasts.show({ id: "reset-error", kind: "error", ...describeRequestFailure(error) });
    } finally {
      setSubmitting(false);
    }
  }

  let submitLabel = "Reset password";
  if (submitting) submitLabel = "Saving…";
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
            <CardTitle>Reset password</CardTitle>
            <CardDescription>Choose a new password for your account.</CardDescription>
          </div>
          <PasswordField
            ref={passwordRef}
            label="New password"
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
          <Button type="submit" className="w-full" loading={submitting} disabled={locked}>
            {!submitting && !locked && <KeyRound aria-hidden="true" />}
            {submitLabel}
          </Button>
        </form>
      </Card>
    </m.div>
  );
}
