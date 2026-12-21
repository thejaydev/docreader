import { useEffect } from "react";

import { useToast } from "@/components/toast/toast";
import { AuthLayout } from "@/components/layout/AuthLayout";
import { LoginForm } from "@/features/auth/components/LoginForm";
import { useSessionState } from "@/features/auth/session/SessionContext";

export function LoginRoute() {
  const state = useSessionState();
  const toasts = useToast();
  const sessionEnded = state.status === "signed_out" && state.reason === "ended";

  useEffect(() => {
    if (sessionEnded) {
      toasts.show({
        id: "session-ended",
        kind: "warning",
        message: "Your session has ended. Sign in again to continue.",
      });
    }
  }, [sessionEnded, toasts]);

  return (
    <AuthLayout>
      <LoginForm />
    </AuthLayout>
  );
}
