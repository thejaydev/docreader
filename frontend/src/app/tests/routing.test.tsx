import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";

import { ToastContext } from "@/components/toast/toast";
import type { ToastInput } from "@/components/toast/toast";
import { SessionProvider } from "@/features/auth/session/SessionProvider";
import { SessionManager } from "@/features/auth/session/SessionManager";
import { INVALID_REFRESH, makeTokenResponse } from "@/test/fixtures";
import type { AuthOptionsFixture } from "@/test/render";
import { NO_OPTIONAL_FEATURES } from "@/test/render";
import { readyReport } from "@/test/systemFixtures";
import { server } from "@/test/server";

import { appRoutes } from "../router";

const REFRESH = "*/api/v1/auth/refresh";
const LOGIN = "*/api/v1/auth/login";
const LOGOUT = "*/api/v1/auth/logout";
const READY = "*/api/v1/health/ready";

// An ordinary user unless a test says otherwise: administrators have their own start page.
function refreshGives(user: Parameters<typeof makeTokenResponse>[0] = {}) {
  server.use(
    http.post(REFRESH, () => HttpResponse.json(makeTokenResponse({ role: "user", ...user }))),
  );
}

function noSession() {
  server.use(http.post(REFRESH, () => HttpResponse.json(INVALID_REFRESH, { status: 401 })));
}

function renderAt(path: string, authOptions: AuthOptionsFixture = NO_OPTIONAL_FEATURES) {
  server.use(
    http.get(READY, () => HttpResponse.json(readyReport)),
    http.get("*/api/v1/auth/options", () => HttpResponse.json(authOptions)),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const shown: ToastInput[] = [];
  const dismissed: string[] = [];
  const manager = new SessionManager({
    onSignedOut: () => undefined,
    wait: () => Promise.resolve(),
  });
  const router = createMemoryRouter(appRoutes, { initialEntries: [path] });
  render(
    <ToastContext.Provider
      value={{
        show: (input) => {
          shown.push(input);
          return input.id ?? "toast";
        },
        dismiss: (id) => {
          dismissed.push(id);
        },
      }}
    >
      <QueryClientProvider client={queryClient}>
        <SessionProvider manager={manager}>
          <RouterProvider router={router} />
        </SessionProvider>
      </QueryClientProvider>
    </ToastContext.Provider>,
  );
  return { router, manager, shown, dismissed, user: userEvent.setup() };
}

describe("opening the app", () => {
  it("announces that the session is being restored, then shows the sign-in page without a session", async () => {
    noSession();

    const { router } = renderAt("/");

    expect(screen.getByRole("status")).toHaveTextContent("Restoring your session");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
  });

  it("goes straight to the start page when the session is restored", async () => {
    refreshGives();

    renderAt("/");

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(
      within(screen.getByTestId("sidebar-user")).getByText("meera.iyer@vnsgu.ac.in"),
    ).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Your account" })).toBeInTheDocument();
    expect(screen.getByText("Welcome back, meera.iyer")).toBeInTheDocument();
  });

  it("sends a user who must change the password to the change-password page from anywhere", async () => {
    refreshGives({ must_change_password: true });

    const { router } = renderAt("/");

    expect(
      await screen.findByRole("heading", { name: "Choose a new password" }),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/change-password");
  });

  it("keeps a user who does not need to change the password away from that page", async () => {
    refreshGives();

    const { router } = renderAt("/change-password");

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
  });

  it("keeps a signed-in user away from the sign-in page", async () => {
    refreshGives();

    const { router } = renderAt("/login");

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
  });

  it("shows a not-found page with a way back", async () => {
    refreshGives();

    renderAt("/no-such-page");

    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /start page/i })).toHaveAttribute("href", "/");
  });
});

describe("a protected page without a session", () => {
  it("remembers where the user wanted to go and returns there after signing in", async () => {
    noSession();
    server.use(
      http.post(LOGIN, () => HttpResponse.json(makeTokenResponse({ must_change_password: true }))),
    );

    const { router, user } = renderAt("/change-password");

    await screen.findByRole("heading", { name: "Sign in" });
    expect(router.state.location.pathname).toBe("/login");
    expect(router.state.location.search).toBe("?next=%2Fchange-password");
    await user.type(screen.getByLabelText("Email"), "meera.iyer@vnsgu.ac.in");
    await user.type(screen.getByLabelText("Password"), "temporary-pass-17");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await screen.findByRole("heading", { name: "Choose a new password" });
    expect(router.state.location.pathname).toBe("/change-password");
  });

  it("ignores a next address that leaves the app", async () => {
    noSession();
    server.use(http.post(LOGIN, () => HttpResponse.json(makeTokenResponse({ role: "user" }))));

    const { router, user } = renderAt("/login?next=https%3A%2F%2Fevil.example%2F");

    await screen.findByRole("heading", { name: "Sign in" });
    await user.type(screen.getByLabelText("Email"), "meera.iyer@vnsgu.ac.in");
    await user.type(screen.getByLabelText("Password"), "river-bank-lantern-42");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
  });
});

describe("signing out and session expiry", () => {
  it("signs the user out and shows the sign-in page without a toast", async () => {
    refreshGives();
    server.use(http.post(LOGOUT, () => new HttpResponse(null, { status: 204 })));
    const { router, shown, user } = renderAt("/");
    await user.click(await screen.findByRole("button", { name: "Sign out" }));

    await screen.findByRole("heading", { name: "Sign in" });

    expect(router.state.location.pathname).toBe("/login");
    expect(shown.filter((toast) => toast.id === "session-ended")).toEqual([]);
  });

  it("returns to sign-in with a warning toast when the server ends the session", async () => {
    refreshGives();
    const { router, manager, shown } = renderAt("/");
    await screen.findByRole("heading", { name: "Dashboard" });
    noSession();

    await act(async () => {
      await manager.refreshAccessToken();
    });

    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/login");
    expect(shown).toContainEqual(
      expect.objectContaining({
        id: "session-ended",
        kind: "warning",
        message: "Your session has ended. Sign in again to continue.",
      }),
    );
  });
});

describe("when the server cannot be reached while opening", () => {
  it("shows a toast with a Try again action and recovers when it is used", async () => {
    refreshGives();
    server.use(http.post(REFRESH, () => HttpResponse.error(), { once: true }));
    const { shown, dismissed } = renderAt("/");

    await waitFor(() => {
      expect(shown.map((toast) => toast.id)).toContain("boot-unreachable");
    });
    const toast = shown.find((candidate) => candidate.id === "boot-unreachable");
    expect(toast).toMatchObject({ kind: "error" });
    expect(toast?.action?.label).toBe("Try again");
    const action = toast?.action;
    action?.onSelect();

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(dismissed).toContain("boot-unreachable");
  });
});

describe("inside the app", () => {
  it("gives an administrator an Overview in place of the Dashboard, with the admin pages", async () => {
    refreshGives({ role: "admin" });
    const { router } = renderAt("/");
    await screen.findByRole("heading", { level: 1, name: "Overview" });

    const menu = screen.getByRole("navigation", { name: "Main" });
    expect(router.state.location.pathname).toBe("/admin");
    expect(within(menu).getByRole("link", { name: "Overview" })).toHaveAttribute("href", "/admin");
    expect(within(menu).queryByRole("link", { name: "Dashboard" })).not.toBeInTheDocument();
    expect(within(menu).getByRole("link", { name: "Users" })).toHaveAttribute("href", "/users");
    expect(within(menu).getByRole("link", { name: "System status" })).toHaveAttribute(
      "href",
      "/system",
    );
    expect(within(menu).getByRole("link", { name: "Evaluation" })).toHaveAttribute(
      "href",
      "/evaluation",
    );
    expect(screen.getByRole("region", { name: "Your account" })).toBeInTheDocument();
  });

  it("hides the admin pages from an ordinary user", async () => {
    refreshGives({ role: "user" });
    renderAt("/");
    await screen.findByRole("heading", { name: "Dashboard" });

    const menu = screen.getByRole("navigation", { name: "Main" });
    expect(within(menu).queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
    expect(within(menu).queryByRole("link", { name: "System status" })).not.toBeInTheDocument();
    expect(within(menu).queryByRole("group", { name: "Admin" })).not.toBeInTheDocument();
  });

  it("sends an ordinary user home with a toast when they open an admin address", async () => {
    refreshGives({ role: "user" });

    const { router, shown } = renderAt("/users");

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
    expect(shown).toContainEqual(expect.objectContaining({ id: "no-access", kind: "error" }));
  });

  it("keeps an ordinary user out of the evaluation page", async () => {
    refreshGives({ role: "user" });

    const { router } = renderAt("/evaluation");

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
  });

  it("keeps an ordinary user out of the admin overview", async () => {
    refreshGives({ role: "user" });

    const { router } = renderAt("/admin");

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
  });

  it("opens the users page for an administrator", async () => {
    refreshGives({ role: "admin" });
    server.use(
      http.get("*/api/v1/users", () =>
        HttpResponse.json({ items: [], total: 0, limit: 20, offset: 0 }),
      ),
    );

    renderAt("/users");

    expect(await screen.findByRole("heading", { name: "Users" })).toBeInTheDocument();
  });

  it("opens the menu as a drawer from the menu button and closes it after choosing a page", async () => {
    refreshGives({ role: "admin" });
    server.use(
      http.get("*/api/v1/users", () =>
        HttpResponse.json({ items: [], total: 0, limit: 20, offset: 0 }),
      ),
    );
    const { router, user } = renderAt("/users");
    await screen.findByRole("heading", { name: "Users" });

    await user.click(screen.getByRole("button", { name: "Open menu" }));
    const drawer = await screen.findByRole("dialog", { name: "Menu" });
    await user.click(within(drawer).getByRole("link", { name: "Overview" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(router.state.location.pathname).toBe("/admin");
  });

  it("has no profile icon in the top bar: account actions live on the dashboard", async () => {
    refreshGives();
    renderAt("/");
    await screen.findByRole("heading", { name: "Dashboard" });

    const header = screen.getByRole("banner");

    expect(within(header).queryByRole("link", { name: "Account" })).not.toBeInTheDocument();
    expect(within(header).getByRole("status")).toBeInTheDocument();
  });

  it("no longer has an account page", async () => {
    refreshGives();

    renderAt("/account");

    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  });

  it("shows the email and the sign-out icon on one row at the bottom of the sidebar", async () => {
    refreshGives();
    renderAt("/");
    await screen.findByRole("heading", { name: "Dashboard" });

    const footer = screen.getByTestId("sidebar-user");
    const email = within(footer).getByText("meera.iyer@vnsgu.ac.in");
    const signOut = within(footer).getByRole("button", { name: "Sign out" });

    expect(email.parentElement?.parentElement).toBe(signOut.parentElement);
  });

  it("shows the system readiness in the top bar", async () => {
    refreshGives();
    renderAt("/");

    expect(await screen.findByText("System ready")).toBeInTheDocument();
  });
});

describe("sign-up and password reset pages", () => {
  it("shows the register form when sign-up is switched on", async () => {
    noSession();
    renderAt("/register", { registration_enabled: true, password_reset_enabled: false });

    expect(await screen.findByRole("heading", { name: "Create account" })).toBeInTheDocument();
  });

  it("says registration is closed when sign-up is switched off", async () => {
    noSession();

    renderAt("/register");

    expect(
      await screen.findByRole("heading", { name: "Registration is closed" }),
    ).toBeInTheDocument();
  });

  it("shows the forgot-password form when email is set up", async () => {
    noSession();
    renderAt("/forgot-password", { registration_enabled: false, password_reset_enabled: true });

    expect(await screen.findByRole("heading", { name: "Forgot password" })).toBeInTheDocument();
  });

  it("explains when password reset by email is not set up", async () => {
    noSession();

    renderAt("/forgot-password");

    expect(
      await screen.findByRole("heading", { name: "Reset by email isn't set up" }),
    ).toBeInTheDocument();
  });

  it("opens the reset page from an emailed link without needing a session", async () => {
    noSession();

    renderAt("/reset-password#token=kT3mQz9RvX1pWb7YcNd4HfLs8AeJg2UoZi5Tt0QxMn6");

    expect(await screen.findByRole("heading", { name: "Reset password" })).toBeInTheDocument();
  });

  it("keeps a signed-in user away from the register page", async () => {
    refreshGives();

    const { router } = renderAt("/register");

    await screen.findByRole("heading", { name: "Dashboard" });
    expect(router.state.location.pathname).toBe("/");
  });
});

describe("page titles in the top bar", () => {
  it.each([
    ["/admin", "Overview"],
    ["/system", "System status"],
    ["/users", "Users"],
  ])("shows the title of %s in the top bar as the only h1", async (path, title) => {
    refreshGives({ role: "admin" });
    server.use(
      http.get("*/api/v1/users", () =>
        HttpResponse.json({ items: [], total: 0, limit: 20, offset: 0 }),
      ),
    );
    renderAt(path);

    const heading = await screen.findByRole("heading", { level: 1, name: title });

    expect(within(screen.getByRole("banner")).getByRole("heading", { level: 1 })).toBe(heading);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("calls the first menu item Dashboard", async () => {
    refreshGives();
    renderAt("/");
    await screen.findByRole("heading", { level: 1, name: "Dashboard" });

    expect(
      within(screen.getByRole("navigation", { name: "Main" })).getByRole("link", {
        name: "Dashboard",
      }),
    ).toHaveAttribute("href", "/");
    expect(screen.queryByText("Home")).not.toBeInTheDocument();
  });
});

describe("an open project", () => {
  const id = "c2a7e4b1-93d5-4f68-8a1c-5e0b7d2f9a34";

  it("shows the project's name as the page title", async () => {
    refreshGives();
    server.use(
      http.get(`*/api/v1/projects/${id}`, () =>
        HttpResponse.json({
          id,
          name: "Monsoon Rainfall Study",
          description: "",
          default_strategy: "simple",
          created_at: "2026-12-18T09:14:22Z",
          updated_at: "2026-12-19T08:02:41Z",
        }),
      ),
    );

    renderAt(`/projects/${id}`);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Monsoon Rainfall Study" }),
    ).toBeInTheDocument();
  });
});
