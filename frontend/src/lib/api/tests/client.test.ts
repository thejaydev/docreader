import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { z } from "zod";

import { server } from "@/test/server";

import { apiRequest } from "../client";
import { ApiError, NetworkError, ResponseShapeError } from "../errors";

const currentUserSchema = z.object({ email: z.string(), role: z.enum(["admin", "user"]) });
const USERS_ME = "*/api/v1/auth/me";

async function failureOf(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("Expected the request to fail, but it succeeded.");
}

describe("apiRequest", () => {
  it("returns data that matches the schema", async () => {
    server.use(
      http.get(USERS_ME, () =>
        HttpResponse.json({ email: "meera.iyer@vnsgu.ac.in", role: "admin" }),
      ),
    );

    const user = await apiRequest("/auth/me", currentUserSchema);

    expect(user).toEqual({ email: "meera.iyer@vnsgu.ac.in", role: "admin" });
  });

  it("calls the path under the configured base path", async () => {
    let calledPath = "";
    server.use(
      http.get(USERS_ME, ({ request }) => {
        calledPath = new URL(request.url).pathname;
        return HttpResponse.json({ email: "meera.iyer@vnsgu.ac.in", role: "user" });
      }),
    );

    await apiRequest("/auth/me", currentUserSchema);

    expect(calledPath).toBe("/api/v1/auth/me");
  });

  it("sends a JSON body with a JSON content type", async () => {
    let contentType: string | null = null;
    let received: unknown;
    server.use(
      http.post("*/api/v1/auth/login", async ({ request }) => {
        contentType = request.headers.get("content-type");
        received = await request.json();
        return HttpResponse.json({ email: "meera.iyer@vnsgu.ac.in", role: "user" });
      }),
    );

    await apiRequest("/auth/login", currentUserSchema, {
      method: "POST",
      body: { email: "meera.iyer@vnsgu.ac.in", password: "river-bank-lantern-42" },
    });

    expect(contentType).toBe("application/json");
    expect(received).toEqual({
      email: "meera.iyer@vnsgu.ac.in",
      password: "river-bank-lantern-42",
    });
  });

  it("turns the standard error body into an ApiError", async () => {
    server.use(
      http.post("*/api/v1/users", () =>
        HttpResponse.json(
          {
            code: "validation_error",
            message: "The request is not valid.",
            trace_id: "9f2c1d7a4b6e",
            field_errors: [{ field: "email", message: "Enter a valid email address." }],
          },
          { status: 422 },
        ),
      ),
    );

    const error = await failureOf(
      apiRequest("/users", currentUserSchema, { method: "POST", body: {} }),
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "validation_error",
      message: "The request is not valid.",
      traceId: "9f2c1d7a4b6e",
      fieldErrors: [{ field: "email", message: "Enter a valid email address." }],
    });
  });

  it("reads Retry-After seconds from a rate-limit response", async () => {
    server.use(
      http.post("*/api/v1/auth/login", () =>
        HttpResponse.json(
          { code: "rate_limited", message: "Too many attempts.", trace_id: "c41e0b" },
          { status: 429, headers: { "Retry-After": "42" } },
        ),
      ),
    );

    const error = await failureOf(
      apiRequest("/auth/login", currentUserSchema, { method: "POST", body: {} }),
    );

    expect(error).toMatchObject({ status: 429, code: "rate_limited", retryAfterSeconds: 42 });
  });

  it("falls back to a generic ApiError when the error body is not the standard shape", async () => {
    server.use(
      http.get(USERS_ME, () =>
        HttpResponse.text("<html><body>Bad gateway</body></html>", {
          status: 502,
          headers: { "x-trace-id": "ab12cd34" },
        }),
      ),
    );

    const error = await failureOf(apiRequest("/auth/me", currentUserSchema));

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502, code: "unexpected_response", traceId: "ab12cd34" });
  });

  it("throws ResponseShapeError when a successful body does not match the schema", async () => {
    server.use(http.get(USERS_ME, () => HttpResponse.json({ email: 42, role: "superuser" })));

    const error = await failureOf(apiRequest("/auth/me", currentUserSchema));

    expect(error).toBeInstanceOf(ResponseShapeError);
    expect((error as Error).message).not.toContain("superuser");
  });

  it("throws NetworkError when the server cannot be reached", async () => {
    server.use(http.get(USERS_ME, () => HttpResponse.error()));

    const error = await failureOf(apiRequest("/auth/me", currentUserSchema));

    expect(error).toBeInstanceOf(NetworkError);
  });

  it("rethrows an abort without wrapping it", async () => {
    server.use(http.get(USERS_ME, () => HttpResponse.json({ email: "a@b.in", role: "user" })));
    const controller = new AbortController();
    controller.abort();

    const error = await failureOf(
      apiRequest("/auth/me", currentUserSchema, { signal: controller.signal }),
    );

    expect(error).toMatchObject({ name: "AbortError" });
  });
});
