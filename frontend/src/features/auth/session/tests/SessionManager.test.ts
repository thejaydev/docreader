import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { INVALID_REFRESH, makeTokenResponse } from "@/test/fixtures";
import { server } from "@/test/server";

import { SessionManager } from "../SessionManager";

const REFRESH = "*/api/v1/auth/refresh";
const LOGIN = "*/api/v1/auth/login";
const LOGOUT = "*/api/v1/auth/logout";
const CHANGE = "*/api/v1/auth/change-password";

function newManager() {
  const onSignedOut = vi.fn();
  const wait = vi.fn(() => Promise.resolve());
  return { manager: new SessionManager({ onSignedOut, wait }), onSignedOut, wait };
}

describe("restoring a session", () => {
  it("signs the user in when the refresh cookie is accepted", async () => {
    server.use(http.post(REFRESH, () => HttpResponse.json(makeTokenResponse())));
    const { manager } = newManager();

    await manager.start();

    expect(manager.getState()).toEqual({ status: "signed_in", user: makeTokenResponse().user });
    expect(manager.getAccessToken()).toBe("access-token-1");
  });

  it("starts signed out when there is no valid cookie", async () => {
    server.use(http.post(REFRESH, () => HttpResponse.json(INVALID_REFRESH, { status: 401 })));
    const { manager } = newManager();

    await manager.start();

    expect(manager.getState()).toEqual({ status: "signed_out", reason: "initial" });
  });

  it("reports the server unreachable on a network failure", async () => {
    server.use(http.post(REFRESH, () => HttpResponse.error()));
    const { manager } = newManager();

    await manager.start();

    expect(manager.getState().status).toBe("unreachable");
  });

  it("reports the server unreachable on a 503", async () => {
    server.use(
      http.post(REFRESH, () =>
        HttpResponse.json(
          { code: "service_unavailable", message: "Try again shortly.", trace_id: "a1" },
          { status: 503 },
        ),
      ),
    );
    const { manager } = newManager();

    await manager.start();

    expect(manager.getState().status).toBe("unreachable");
  });

  it("waits and retries once when another tab is refreshing", async () => {
    let calls = 0;
    server.use(
      http.post(REFRESH, () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json(
              { code: "refresh_in_progress", message: "Retry once.", trace_id: "b2" },
              { status: 401 },
            )
          : HttpResponse.json(makeTokenResponse());
      }),
    );
    const { manager, wait } = newManager();

    await manager.start();

    expect(wait).toHaveBeenCalledTimes(1);
    expect(manager.getState().status).toBe("signed_in");
  });

  it("does not sign the user out when the other tab is still refreshing after the retry", async () => {
    server.use(
      http.post(REFRESH, () =>
        HttpResponse.json(
          { code: "refresh_in_progress", message: "Retry once.", trace_id: "b2" },
          { status: 401 },
        ),
      ),
    );
    const { manager } = newManager();

    await manager.start();

    expect(manager.getState().status).toBe("unreachable");
  });

  it("restores only once even when started twice", async () => {
    let calls = 0;
    server.use(
      http.post(REFRESH, () => {
        calls += 1;
        return HttpResponse.json(makeTokenResponse());
      }),
    );
    const { manager } = newManager();

    await Promise.all([manager.start(), manager.start()]);

    expect(calls).toBe(1);
  });

  it("can be retried after the server was unreachable", async () => {
    server.use(http.post(REFRESH, () => HttpResponse.json(makeTokenResponse())));
    server.use(http.post(REFRESH, () => HttpResponse.error(), { once: true }));
    const { manager } = newManager();
    await manager.start();

    await manager.retryRestore();

    expect(manager.getState().status).toBe("signed_in");
  });
});

describe("signing in and out", () => {
  it("signs in with the tokens the server returns", async () => {
    let received: unknown;
    server.use(
      http.post(LOGIN, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(makeTokenResponse({ must_change_password: true }));
      }),
    );
    const { manager } = newManager();

    await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");

    expect(received).toEqual({
      email: "meera.iyer@vnsgu.ac.in",
      password: "river-bank-lantern-42",
    });
    expect(manager.getState()).toMatchObject({
      status: "signed_in",
      user: { must_change_password: true },
    });
  });

  it("lets the caller handle a failed sign-in and stays signed out", async () => {
    server.use(
      http.post(LOGIN, () =>
        HttpResponse.json(
          {
            code: "invalid_credentials",
            message: "Email or password is incorrect.",
            trace_id: "c3",
          },
          { status: 401 },
        ),
      ),
    );
    const { manager } = newManager();

    await expect(manager.login("meera.iyer@vnsgu.ac.in", "wrong")).rejects.toMatchObject({
      code: "invalid_credentials",
    });
    expect(manager.getState().status).toBe("restoring");
  });

  it("never writes the token to browser storage", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(makeTokenResponse())));
    const { manager } = newManager();

    await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");

    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);
    expect(JSON.stringify(manager.getState())).not.toContain("access-token-1");
  });

  it("signs out and clears cached data when the server confirms", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(makeTokenResponse())));
    server.use(http.post(LOGOUT, () => new HttpResponse(null, { status: 204 })));
    const { manager, onSignedOut } = newManager();
    await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");

    const outcome = await manager.logout();

    expect(outcome).toEqual({ serverConfirmed: true });
    expect(manager.getState()).toEqual({ status: "signed_out", reason: "logged_out" });
    expect(manager.getAccessToken()).toBeNull();
    expect(onSignedOut).toHaveBeenCalledTimes(1);
  });

  it("signs out locally and says so when the server cannot be reached", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(makeTokenResponse())));
    server.use(http.post(LOGOUT, () => HttpResponse.error()));
    const { manager } = newManager();
    await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");

    const outcome = await manager.logout();

    expect(outcome).toEqual({ serverConfirmed: false });
    expect(manager.getState().status).toBe("signed_out");
  });
});

describe("refreshing the access token", () => {
  async function signedIn() {
    server.use(http.post(LOGIN, () => HttpResponse.json(makeTokenResponse())));
    const context = newManager();
    await context.manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");
    return context;
  }

  it("shares one request between simultaneous callers", async () => {
    const { manager } = await signedIn();
    let calls = 0;
    server.use(
      http.post(REFRESH, () => {
        calls += 1;
        return HttpResponse.json(makeTokenResponse({}, "access-token-2"));
      }),
    );

    const results = await Promise.all([manager.refreshAccessToken(), manager.refreshAccessToken()]);

    expect(results).toEqual([true, true]);
    expect(calls).toBe(1);
    expect(manager.getAccessToken()).toBe("access-token-2");
  });

  it("ends the session when the server rejects the refresh cookie", async () => {
    const { manager, onSignedOut } = await signedIn();
    server.use(http.post(REFRESH, () => HttpResponse.json(INVALID_REFRESH, { status: 401 })));

    const refreshed = await manager.refreshAccessToken();

    expect(refreshed).toBe(false);
    expect(manager.getState()).toEqual({ status: "signed_out", reason: "ended" });
    expect(manager.getAccessToken()).toBeNull();
    expect(onSignedOut).toHaveBeenCalledTimes(1);
  });

  it("keeps the session when the server cannot be reached", async () => {
    const { manager, onSignedOut } = await signedIn();
    server.use(http.post(REFRESH, () => HttpResponse.error()));

    const refreshed = await manager.refreshAccessToken();

    expect(refreshed).toBe(false);
    expect(manager.getState().status).toBe("signed_in");
    expect(onSignedOut).not.toHaveBeenCalled();
  });
});

describe("changing the password", () => {
  it("replaces the session with the fresh one the server returns", async () => {
    server.use(
      http.post(LOGIN, () => HttpResponse.json(makeTokenResponse({ must_change_password: true }))),
    );
    let received: unknown;
    server.use(
      http.post(CHANGE, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(
          makeTokenResponse({ must_change_password: false }, "access-token-3"),
        );
      }),
    );
    const { manager } = newManager();
    await manager.login("meera.iyer@vnsgu.ac.in", "temporary-pass-17");

    await manager.changePassword("temporary-pass-17", "Harbour-Lantern-Ridge-58!");

    expect(received).toEqual({
      current_password: "temporary-pass-17",
      new_password: "Harbour-Lantern-Ridge-58!",
    });
    expect(manager.getState()).toMatchObject({
      status: "signed_in",
      user: { must_change_password: false },
    });
    expect(manager.getAccessToken()).toBe("access-token-3");
  });
});

describe("subscribing to changes", () => {
  it("notifies listeners when the state changes and stops after unsubscribing", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json(makeTokenResponse())));
    const { manager } = newManager();
    const listener = vi.fn();
    const unsubscribe = manager.subscribe(listener);

    await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");
    unsubscribe();
    await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");

    expect(listener).toHaveBeenCalledTimes(1);
  });
});
