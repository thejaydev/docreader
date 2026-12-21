import type { ToastApi } from "@/components/toast/toast";
import { ApiError } from "@/lib/api/errors";
import { describeRequestFailure } from "@/lib/api/failureMessage";

export const EMAIL_TAKEN_MESSAGE = "This email is already registered.";

export function reportUserFailure(
  error: unknown,
  toasts: ToastApi,
  onEmailTaken?: (message: string) => void,
): void {
  if (error instanceof ApiError && error.code === "email_taken" && onEmailTaken) {
    onEmailTaken(EMAIL_TAKEN_MESSAGE);
    return;
  }
  toasts.show({ id: "users-action-failed", kind: "error", ...describeRequestFailure(error) });
}
