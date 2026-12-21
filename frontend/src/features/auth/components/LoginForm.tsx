import { Info, LogIn } from "lucide-react";
import { useAnimate, useReducedMotion } from "motion/react";
import * as m from "motion/react-m";
import { useEffect, useRef, useState } from "react";
import type { SubmitEvent } from "react";
import { Link } from "react-router";

import { useToast } from "@/components/toast/toast";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { PasswordField, TextField } from "@/components/ui/TextField";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";
import { formatWait, useCountdown } from "@/lib/hooks/useCountdown";
import { fadeUp } from "@/lib/motion";

import { firstMessagePerField, loginFormSchema, serverFieldMessages } from "../formSchemas";
import type { FieldMessages } from "../formSchemas";
import { handleRateLimit } from "../rateLimit";
import { useAuthOptions } from "../hooks/useAuthOptions";
import { useSessionManager } from "../session/SessionContext";

const SHAKE_OFFSETS = [0, -8, 8, -6, 6, 0];
const SERVER_FIELDS = { email: "email", password: "password" };

export function LoginForm() {
  const session = useSessionManager();
  const toasts = useToast();
  const reduceMotion = useReducedMotion();
  const [scope, animate] = useAnimate<HTMLDivElement>();
  const { secondsLeft, start: startCountdown } = useCountdown();
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FieldMessages>({});
  const [passwordRejected, setPasswordRejected] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const locked = secondsLeft > 0;
  const options = useAuthOptions();
  const canReset = options.data?.password_reset_enabled !== false;
  const canRegister = options.data?.registration_enabled !== false;

  useEffect(() => {
    emailRef.current?.focus();
  }, []);

  function shake() {
    if (reduceMotion === true) return;
    void animate(scope.current, { x: SHAKE_OFFSETS }, { duration: 0.35 });
  }

  function focusFirstError(messages: FieldMessages) {
    (messages.email === undefined ? passwordRef : emailRef).current?.focus();
  }

  function handleFailure(error: unknown) {
    if (error instanceof ApiError && error.code === "invalid_credentials") {
      toasts.show({
        id: "login-failed",
        kind: "error",
        message: "Email or password is incorrect.",
      });
      setPassword("");
      setPasswordRejected(true);
      passwordRef.current?.focus();
      shake();
      return;
    }
    if (handleRateLimit(error, toasts, startCountdown, "login-rate-limited")) return;
    if (error instanceof ApiError) {
      const fromServer = serverFieldMessages(error.fieldErrors, SERVER_FIELDS);
      if (Object.keys(fromServer).length > 0) {
        setErrors(fromServer);
        focusFirstError(fromServer);
        return;
      }
    }
    toasts.show({ id: "login-error", kind: "error", ...describeRequestFailure(error) });
  }

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting || locked) return;
    const parsed = loginFormSchema.safeParse({ email, password });
    if (!parsed.success) {
      const messages = firstMessagePerField(parsed.error);
      setErrors(messages);
      focusFirstError(messages);
      return;
    }
    setErrors({});
    setPasswordRejected(false);
    setSubmitting(true);
    try {
      await session.login(parsed.data.email, parsed.data.password);
    } catch (error) {
      handleFailure(error);
    } finally {
      setSubmitting(false);
    }
  }

  let submitLabel = "Sign in";
  if (submitting) submitLabel = "Signing in…";
  else if (locked) submitLabel = `Try again in ${formatWait(secondsLeft)}`;

  return (
    <m.div {...fadeUp}>
      <Card ref={scope}>
        <form
          noValidate
          aria-busy={submitting}
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          className="space-y-4"
        >
          <div className="space-y-1">
            <CardTitle>Sign in</CardTitle>
            <CardDescription>Use the account your administrator created for you.</CardDescription>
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
            name="password"
            autoComplete="current-password"
            value={password}
            readOnly={submitting}
            error={errors.password}
            invalid={passwordRejected}
            onChange={(event) => {
              setPassword(event.target.value);
              setPasswordRejected(false);
            }}
          />
          {canReset && (
            <Link
              to="/forgot-password"
              className="-mt-2 block w-fit text-[0.6875rem] text-muted-foreground underline underline-offset-4 hover:bg-foreground hover:text-background"
            >
              Forgot your password?
            </Link>
          )}
          <Button type="submit" className="w-full" loading={submitting} disabled={locked}>
            {!submitting && !locked && <LogIn aria-hidden="true" />}
            {submitLabel}
          </Button>
          <div className="space-y-1 text-sm">
            {!canReset && (
              <p className="flex items-start gap-2 text-xs text-muted-foreground">
                <Info aria-hidden="true" className="mt-px size-4 shrink-0" />
                <span>Forgot your password? Ask an administrator to reset it.</span>
              </p>
            )}
            {canRegister && (
              <p className="text-center text-sm text-muted-foreground">
                Don't have an account?{" "}
                <Link
                  to="/register"
                  className="font-bold text-foreground underline underline-offset-4 hover:bg-foreground hover:text-background"
                >
                  Sign up
                </Link>
              </p>
            )}
          </div>
        </form>
      </Card>
    </m.div>
  );
}
