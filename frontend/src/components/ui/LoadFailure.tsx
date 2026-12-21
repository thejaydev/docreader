import { RefreshCw } from "lucide-react";

import { Button } from "./button";

export function LoadFailure({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-wrap items-center gap-4 border-2 border-destructive p-4">
      <p className="text-sm font-bold text-destructive">{message}</p>
      <Button
        variant="secondary"
        size="icon"
        aria-label="Try loading again"
        title="Try loading again"
        onClick={onRetry}
      >
        <RefreshCw aria-hidden="true" />
      </Button>
    </div>
  );
}
