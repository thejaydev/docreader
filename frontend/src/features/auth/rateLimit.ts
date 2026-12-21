import type { ToastApi } from "@/components/toast/toast";
import { ApiError } from "@/lib/api/errors";
import { formatWait } from "@/lib/hooks/useCountdown";

const DEFAULT_RETRY_SECONDS = 60;

export function handleRateLimit(
  error: unknown,
  toasts: ToastApi,
  startCountdown: (seconds: number) => void,
  toastId: string,
): boolean {
  if (!(error instanceof ApiError) || error.status !== 429) return false;
  const seconds = error.retryAfterSeconds ?? DEFAULT_RETRY_SECONDS;
  startCountdown(seconds);
  toasts.show({
    id: toastId,
    kind: "warning",
    message: `Too many attempts. Try again in ${formatWait(seconds)}.`,
  });
  return true;
}
