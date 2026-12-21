import { useEffect } from "react";

import { describeRequestFailure } from "@/lib/api/failureMessage";

import { useToast } from "./toast";

export function useErrorToast(error: Error | null, id: string): void {
  const toasts = useToast();
  useEffect(() => {
    if (error !== null) toasts.show({ id, kind: "error", ...describeRequestFailure(error) });
  }, [error, id, toasts]);
}
