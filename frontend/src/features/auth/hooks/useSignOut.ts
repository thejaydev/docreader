import { useCallback } from "react";

import { useToast } from "@/components/toast/toast";

import { useSessionManager } from "../session/SessionContext";

export function useSignOut(): () => Promise<void> {
  const session = useSessionManager();
  const toasts = useToast();

  return useCallback(async () => {
    const { serverConfirmed } = await session.logout();
    if (!serverConfirmed) {
      toasts.show({
        id: "sign-out-unconfirmed",
        kind: "warning",
        message:
          "You were signed out here, but the server could not be reached to end the session.",
      });
    }
  }, [session, toasts]);
}
