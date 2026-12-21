import { Wordmark } from "@/components/ui/Wordmark";
import { LoaderCircle } from "lucide-react";

import { useAfterDelay } from "@/lib/hooks/useAfterDelay";

const SPINNER_DELAY_MS = 150;

export function BootScreen() {
  const showProgress = useAfterDelay(SPINNER_DELAY_MS);
  return (
    <main className="grid min-h-dvh place-items-center px-4">
      <div className="flex flex-col items-center gap-4 text-muted-foreground">
        <Wordmark className="text-foreground" />
        {showProgress && (
          <LoaderCircle
            aria-hidden="true"
            className="size-5 animate-spin motion-reduce:animate-none"
          />
        )}
        <p role="status" className={showProgress ? "text-sm" : "sr-only"}>
          Restoring your session…
        </p>
      </div>
    </main>
  );
}
