import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

import { server } from "@/test/server";

import { setAuthBridge } from "../authBridge";
import { apiRequest } from "../client";
import { ApiError } from "../errors";

const ME = "*/api/v1/auth/me";
const meSchema = z.object({ email: z.string() });
const expiredBody = { code: "token_expired", message: "Your session has expired.", trace_id: "e1" };

afterEach(() => {
  setAuthBridge(null);
});

function bridgeWithTokens(tokens: string[], refresh: () => Promise<boolean>) {
  let index = 0;
  setAuthBridge({
    getAccessToken: () => tokens[Math.min(index, tokens.length - 1)] ?? null,
    refreshAccessToken: async () => {
      const refreshed = await refresh();
      index += 1;
      return refreshed;
    },
  });
}

describe("apiRequest with a signed-in session", () => {
  it("sends the access token as a bearer token", async () => {
    let header: string | null = null;
    server.use(
      http.get(ME, ({ request }) => {
        header = request.headers.get("authorization");
        return HttpResponse.json({ email: "meera.iyer@vnsgu.ac.in" });
      }),
    );
    bridgeWithTokens(["token-a"], () => Promise.resolve(true));

    await apiRequest("/auth/me", meSchema);

    expect(header).toBe("Bearer token-a");
  });

  it("does not send a token when the request opts out", async () => {
    let header: string | null = "unset";
    server.use(
      http.get(ME, ({ request }) => {
        header = request.headers.get("authorization");
        return HttpResponse.json({ email: "meera.iyer@vnsgu.ac.in" });
      }),
    );
    bridgeWithTokens(["token-a"], () => Promise.resolve(true));

    await apiRequest("/auth/me", meSchema, { auth: false });

    expect(header).toBeNull();
  });

  it("refreshes once and retries when the token has expired", async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.get(ME, ({ request }) => {
        const token = request.headers.get("authorization");
        seen.push(token);
        return token === "Bearer token-b"
          ? HttpResponse.json({ email: "meera.iyer@vnsgu.ac.in" })
          : HttpResponse.json(expiredBody, { status: 401 });
      }),
    );
    const refresh = vi.fn(() => Promise.resolve(true));
    bridgeWithTokens(["token-a", "token-b"], refresh);

    const user = await apiRequest("/auth/me", meSchema);

    expect(user).toEqual({ email: "meera.iyer@vnsgu.ac.in" });
    expect(refresh).toHaveBeenCalledTimes(1);
    expect(seen).toEqual(["Bearer token-a", "Bearer token-b"]);
  });

  it("throws the original error when the refresh fails", async () => {
    server.use(http.get(ME, () => HttpResponse.json(expiredBody, { status: 401 })));
    bridgeWithTokens(["token-a"], () => Promise.resolve(false));

    await expect(apiRequest("/auth/me", meSchema)).rejects.toMatchObject({
      status: 401,
      code: "token_expired",
    });
  });

  it("retries only once when the new token is also rejected", async () => {
    let calls = 0;
    server.use(
      http.get(ME, () => {
        calls += 1;
        return HttpResponse.json(expiredBody, { status: 401 });
      }),
    );
    const refresh = vi.fn(() => Promise.resolve(true));
    bridgeWithTokens(["token-a", "token-b"], refresh);

    await expect(apiRequest("/auth/me", meSchema)).rejects.toBeInstanceOf(ApiError);
    expect(calls).toBe(2);
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("does not refresh for a 401 that is not about the token", async () => {
    server.use(
      http.get(ME, () =>
        HttpResponse.json(
          {
            code: "invalid_credentials",
            message: "Email or password is incorrect.",
            trace_id: "c1",
          },
          { status: 401 },
        ),
      ),
    );
    const refresh = vi.fn(() => Promise.resolve(true));
    bridgeWithTokens(["token-a"], refresh);

    await expect(apiRequest("/auth/me", meSchema)).rejects.toMatchObject({
      code: "invalid_credentials",
    });
    expect(refresh).not.toHaveBeenCalled();
  });
});
