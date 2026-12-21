import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { makeTokenResponse } from "@/test/fixtures";
import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";
import { configReport, modelsReport, notReadyReport, readyReport } from "@/test/systemFixtures";

import { DashboardPage } from "../components/DashboardPage";

const READY = "*/api/v1/health/ready";
const MODELS = "*/api/v1/models";

const degradedReport = {
  status: "degraded",
  checks: [
    { name: "Database", status: "pass", detail: "schema 0004" },
    {
      name: "Ollama",
      status: "warn",
      detail: "reachable, slow",
      remediation: "Close other heavy apps to free memory.",
    },
  ],
};

function serve(readiness: object = readyReport, status = 200, models: object = modelsReport) {
  server.use(
    http.get(READY, () => HttpResponse.json(readiness, { status })),
    http.get(MODELS, () => HttpResponse.json(models)),
    http.get("*/api/v1/config", () => HttpResponse.json(configReport)),
  );
}

async function setup(user: Parameters<typeof createSignedInSession>[0] = { role: "user" }) {
  const manager = await createSignedInSession({
    email: "kavita.joshi@vnsgu.ac.in",
    created_at: "2026-12-05T10:00:00Z",
    last_login_at: "2026-12-19T08:02:41Z",
    ...user,
  });
  const view = renderWithProviders(<DashboardPage />, { manager });
  return { ...view, user: userEvent.setup() };
}

describe("DashboardPage welcome and account", () => {
  it("greets the user by the name part of their email", async () => {
    serve();
    await setup();

    expect(screen.getByText("Welcome back, kavita.joshi")).toBeInTheDocument();
  });

  it("shows the user's own account details from the session, with no request", async () => {
    serve();
    await setup();

    const card = screen.getByRole("region", { name: "Your account" });
    expect(within(card).getByText("kavita.joshi@vnsgu.ac.in")).toBeInTheDocument();
    expect(within(card).getByText("user")).toBeInTheDocument();
    expect(within(card).getByText(/5 Dec 2026/)).toBeInTheDocument();
    expect(within(card).getByText(/19 Dec 2026/)).toBeInTheDocument();
  });

  it("says Never when the user has not signed in before", async () => {
    serve();
    await setup({ role: "user", last_login_at: null });

    expect(
      within(screen.getByRole("region", { name: "Your account" })).getByText("Never"),
    ).toBeInTheDocument();
  });

  it("shows the same dashboard to an administrator, with nothing about other users", async () => {
    serve();
    await setup({ role: "admin" });

    expect(screen.getByRole("region", { name: "Your account" })).toBeInTheDocument();
    expect(screen.queryByText(/accounts|users/i)).not.toBeInTheDocument();
  });
});

describe("DashboardPage service card", () => {
  it("says the system is ready and lists each model's state", async () => {
    serve();
    await setup();

    const card = screen.getByRole("region", { name: "Service" });
    expect(await within(card).findByText("Ready to answer questions")).toBeInTheDocument();
    expect(within(card).getByText("llama3.2:3b")).toBeInTheDocument();
    expect(within(card).getByText("qwen2.5:7b")).toBeInTheDocument();
    expect(within(card).getByText(/checked \d{2}:\d{2}:\d{2}/i)).toBeInTheDocument();
  });

  it("marks a missing model as Missing", async () => {
    serve();
    await setup();

    const card = screen.getByRole("region", { name: "Service" });
    await within(card).findByText("Ready to answer questions");
    expect(within(card).getAllByText("Ready", { selector: "span" }).length).toBeGreaterThan(0);
    expect(within(card).getByText("Missing")).toBeInTheDocument();
  });

  it("shows warnings with their fix text when the system needs attention", async () => {
    serve(degradedReport, 200);
    await setup();

    const card = screen.getByRole("region", { name: "Service" });
    expect(await within(card).findByText("Needs attention")).toBeInTheDocument();
    expect(within(card).getByText("Ollama")).toBeInTheDocument();
    expect(within(card).getByText("Close other heavy apps to free memory.")).toBeInTheDocument();
    expect(within(card).queryByText("Database")).not.toBeInTheDocument();
  });

  it("shows a failing check and how to fix it when the system is not ready (HTTP 503)", async () => {
    serve(notReadyReport, 503);
    await setup();

    const card = screen.getByRole("region", { name: "Service" });
    expect(await within(card).findByText("Not ready")).toBeInTheDocument();
    expect(within(card).getByText("Start it with: ollama serve")).toBeInTheDocument();
  });

  it("shows placeholders with the final layout while loading", async () => {
    serve();
    await setup();

    expect(screen.getByRole("status", { name: /loading service status/i })).toBeInTheDocument();
    await screen.findByText("Ready to answer questions");
    expect(
      screen.queryByRole("status", { name: /loading service status/i }),
    ).not.toBeInTheDocument();
  });

  it("says it couldn't check, keeps the account card, tells the user with a toast, and recovers on Try again", async () => {
    serve();
    server.use(http.get(READY, () => HttpResponse.error(), { once: true }));
    const { user, toasts } = await setup();

    const card = screen.getByRole("region", { name: "Service" });
    expect(await within(card).findByText("Couldn't check the service")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Your account" })).toBeInTheDocument();
    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });

    await user.click(within(card).getByRole("button", { name: "Try again" }));

    expect(await within(card).findByText("Ready to answer questions")).toBeInTheDocument();
  });

  it("checks again from the refresh button", async () => {
    let calls = 0;
    server.use(
      http.get(READY, () => {
        calls += 1;
        return HttpResponse.json(readyReport);
      }),
      http.get(MODELS, () => HttpResponse.json(modelsReport)),
    );
    const { user } = await setup();
    await screen.findByText("Ready to answer questions");

    await user.click(screen.getByRole("button", { name: "Check again" }));

    await waitFor(() => {
      expect(calls).toBe(2);
    });
  });
});

describe("DashboardPage service refresh and layout", () => {
  it("marks the service card busy and spins the refresh icon while checking again, then settles", async () => {
    let calls = 0;
    server.use(
      http.get(READY, async () => {
        calls += 1;
        if (calls > 1) await delay(150);
        return HttpResponse.json(readyReport);
      }),
      http.get(MODELS, () => HttpResponse.json(modelsReport)),
    );
    const { user } = await setup();
    const card = screen.getByRole("region", { name: "Service" });
    await within(card).findByText("Ready to answer questions");
    expect(card).toHaveAttribute("aria-busy", "false");

    await user.click(screen.getByRole("button", { name: "Check again" }));

    await waitFor(() => {
      expect(card).toHaveAttribute("aria-busy", "true");
    });
    expect(screen.getByRole("button", { name: "Check again" }).querySelector("svg")).toHaveClass(
      "animate-spin",
    );
    expect(within(card).getByText("Ready to answer questions")).toBeInTheDocument();
    await waitFor(() => {
      expect(card).toHaveAttribute("aria-busy", "false");
    });
    expect(
      screen.getByRole("button", { name: "Check again" }).querySelector("svg"),
    ).not.toHaveClass("animate-spin");
  });

  it("ignores a second click while a check is already running", async () => {
    let calls = 0;
    server.use(
      http.get(READY, async () => {
        calls += 1;
        await delay(120);
        return HttpResponse.json(readyReport);
      }),
      http.get(MODELS, () => HttpResponse.json(modelsReport)),
    );
    const { user } = await setup();
    await screen.findByText("Ready to answer questions");
    const before = calls;

    await user.click(screen.getByRole("button", { name: "Check again" }));
    await user.click(screen.getByRole("button", { name: "Check again" }));

    await waitFor(() => {
      expect(screen.getByRole("region", { name: "Service" })).toHaveAttribute("aria-busy", "false");
    });
    expect(calls - before).toBe(1);
  });

  it("gives the account and service cards the same height by stretching them in one row", async () => {
    serve();
    await setup();

    const account = screen.getByRole("region", { name: "Your account" });
    const service = screen.getByRole("region", { name: "Service" });

    expect(account.parentElement?.parentElement).toBe(service.parentElement?.parentElement);
    expect(account.parentElement?.parentElement).toHaveClass("items-stretch");
    expect(account).toHaveClass("h-full");
    expect(service).toHaveClass("h-full");
  });
});

describe("DashboardPage workspace counts", () => {
  const STATS = "*/api/v1/stats";
  const counts = { projects: 3, documents: 7, chat_sessions: 12 };
  const workspace = () => screen.getByRole("region", { name: /your workspace/i });
  const figure = (label: string) => within(workspace()).getByText(label).parentElement;

  it("shows how many projects, documents and chat sessions the user has, and nothing else", async () => {
    serve();
    server.use(http.get(STATS, () => HttpResponse.json(counts)));
    await setup();

    await within(workspace()).findByText("12");
    expect(figure("Projects")).toHaveTextContent("3");
    expect(figure("Documents")).toHaveTextContent("7");
    expect(figure("Chat sessions")).toHaveTextContent("12");
    expect(within(workspace()).queryByRole("button")).not.toBeInTheDocument();
    expect(within(workspace()).queryByText(/coming soon/i)).not.toBeInTheDocument();
  });

  it("shows zero as a number", async () => {
    serve();
    server.use(
      http.get(STATS, () => HttpResponse.json({ projects: 0, documents: 0, chat_sessions: 0 })),
    );
    await setup();

    expect(await within(workspace()).findAllByText("0")).toHaveLength(3);
  });

  it("shows placeholders while counting", async () => {
    serve();
    server.use(http.get(STATS, () => HttpResponse.json(counts)));
    await setup();

    expect(screen.getByRole("status", { name: /loading your counts/i })).toBeInTheDocument();
    await within(workspace()).findByText("12");
    expect(screen.queryByRole("status", { name: /loading your counts/i })).not.toBeInTheDocument();
  });

  it.each([
    ["a failed request", () => HttpResponse.error()],
    ["a malformed answer", () => HttpResponse.json({ projects: "many" })],
  ])("says it couldn't count after %s, without showing zeros, and retries", async (_, fail) => {
    serve();
    let broken = true;
    server.use(http.get(STATS, () => (broken ? fail() : HttpResponse.json(counts))));
    const { user } = await setup();

    const retry = await within(workspace()).findByRole(
      "button",
      { name: "Try again" },
      { timeout: 4000 },
    );
    expect(within(workspace()).getByRole("alert")).toHaveTextContent(/couldn't load your counts/i);
    expect(within(workspace()).queryByText("0")).not.toBeInTheDocument();

    broken = false;
    await user.click(retry);

    expect(await within(workspace()).findByText("12")).toBeInTheDocument();
  });
});

describe("DashboardPage account dialogs", () => {
  function changeRoute(body: object | null, status = 200) {
    server.use(
      http.post("*/api/v1/auth/change-password", () =>
        body === null ? new HttpResponse(null, { status }) : HttpResponse.json(body, { status }),
      ),
    );
  }

  it("opens a Your account dialog with the full details, then closes on Escape and returns focus to the button", async () => {
    serve();
    const { user } = await setup();
    const button = screen.getByRole("button", { name: /your account/i });

    await user.click(button);
    const dialog = await screen.findByRole("dialog", { name: "Your account" });

    expect(within(dialog).getByText("kavita.joshi@vnsgu.ac.in")).toBeInTheDocument();
    expect(within(dialog).getByText("Active")).toBeInTheDocument();
    expect(within(dialog).getByText(/administrator/i)).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(button).toHaveFocus();
  });

  it("opens a Change password dialog with the cursor in the current-password field", async () => {
    serve();
    const { user } = await setup();

    await user.click(screen.getByRole("button", { name: /change password/i }));

    const dialog = await screen.findByRole("dialog", { name: "Change password" });
    expect(within(dialog).getByLabelText("Current password")).toHaveFocus();
    expect(within(dialog).getByLabelText("New password")).toBeInTheDocument();
    expect(within(dialog).getByRole("list", { name: "Password requirements" })).toBeInTheDocument();
  });

  it("closes the Change password dialog and confirms with a toast once the password changed", async () => {
    serve();
    changeRoute({ ...makeTokenResponse({ role: "user" }, "access-token-5") });
    const { user, toasts } = await setup();
    await user.click(screen.getByRole("button", { name: /change password/i }));
    const dialog = await screen.findByRole("dialog", { name: "Change password" });

    await user.type(within(dialog).getByLabelText("Current password"), "River-Bank-Lantern-42!");
    await user.type(within(dialog).getByLabelText("New password"), "Copper-Window-82-Slowly!");
    await user.type(
      within(dialog).getByLabelText("Confirm new password"),
      "Copper-Window-82-Slowly!",
    );
    await user.click(within(dialog).getByRole("button", { name: "Change password" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "success" }));
  });

  it("keeps the dialog open and says so when the current password is wrong", async () => {
    serve();
    changeRoute({ code: "invalid_current_password", message: "Wrong.", trace_id: "e5" }, 400);
    const { user, toasts } = await setup();
    await user.click(screen.getByRole("button", { name: /change password/i }));
    const dialog = await screen.findByRole("dialog", { name: "Change password" });

    await user.type(within(dialog).getByLabelText("Current password"), "not-the-one-123");
    await user.type(within(dialog).getByLabelText("New password"), "Copper-Window-82-Slowly!");
    await user.type(
      within(dialog).getByLabelText("Confirm new password"),
      "Copper-Window-82-Slowly!",
    );
    await user.click(within(dialog).getByRole("button", { name: "Change password" }));

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(screen.getByRole("dialog", { name: "Change password" })).toBeInTheDocument();
  });
});
