import { ApiError, NetworkError } from "./errors";

export interface FailureMessage {
  message: string;
  reference?: string;
}

export function describeRequestFailure(error: unknown): FailureMessage {
  if (error instanceof NetworkError) {
    return { message: "Can't reach the server. Check that the backend is running." };
  }
  if (error instanceof ApiError) {
    return error.traceId === null
      ? { message: error.message }
      : { message: error.message, reference: error.traceId };
  }
  return { message: "Something went wrong. Try again." };
}
