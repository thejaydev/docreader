import { describe, expect, it } from "vitest";

import { ApiError, NetworkError, ResponseShapeError } from "../errors";
import { shouldRetry } from "../queryClient";

function apiError(status: number): ApiError {
  return new ApiError({ status, code: "any", message: "Failed.", traceId: "t1" });
}

describe("shouldRetry", () => {
  it("retries a network failure, twice at most", () => {
    const error = new NetworkError("/auth/me");
    expect(shouldRetry(0, error)).toBe(true);
    expect(shouldRetry(1, error)).toBe(true);
    expect(shouldRetry(2, error)).toBe(false);
  });

  it.each([502, 503, 504])("retries a %i from the server", (status) => {
    expect(shouldRetry(0, apiError(status))).toBe(true);
  });

  it.each([400, 401, 403, 404, 409, 422, 429, 500])("does not retry a %i", (status) => {
    expect(shouldRetry(0, apiError(status))).toBe(false);
  });

  it("does not retry a response that failed validation", () => {
    expect(shouldRetry(0, new ResponseShapeError("/auth/me"))).toBe(false);
  });

  it("does not retry an unknown error", () => {
    expect(shouldRetry(0, new Error("boom"))).toBe(false);
  });
});
