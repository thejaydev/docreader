import { useEffect } from "react";

import { useToast } from "@/components/toast/toast";
import { WifiOff } from "lucide-react";

import { Wordmark } from "@/components/ui/Wordmark";

import { useSessionManager } from "../session/SessionContext";

const TOAST_ID = "boot-unreachable";

export function BootUnreachable() {
  const session = useSessionManager();
  const toasts = useToast();

  useEffect(() => {
    toasts.show({
      id: TOAST_ID,
      kind: "error",
      message: "Can't reach the server. Check that the backend is running, then try again.",
      action: {
        label: "Try again",
        onSelect: () => {
          void session.retryRestore();
        },
      },
    });
    return () => {
      toasts.dismiss(TOAST_ID);
    };
  }, [session, toasts]);

  return (
    <main className="grid min-h-dvh place-items-center px-4">
      <div className="flex flex-col items-center gap-3">
        <Wordmark />
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <WifiOff aria-hidden="true" className="size-4" />
          Not connected
        </p>
      </div>
    </main>
  );
}
