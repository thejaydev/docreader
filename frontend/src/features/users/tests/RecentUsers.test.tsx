import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { makeUser } from "@/test/fixtures";
import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { RecentUsers } from "../components/RecentUsers";

const USERS = "*/api/v1/users";

function account(email: string, extra: Partial<Record<string, unknown>> = {}) {
  return {
    ...makeUser({ email, id: crypto.randomUUID() }),
    failed_login_count: 0,
    locked_until: null,
    password_changed_at: "2026-12-18T09:14:22Z",
    ...extra,
  };
}

const page = (items: object[]) => ({ items, total: items.length, limit: 10, offset: 0 });

async function setup() {
  const manager = await createSignedInSession({ role: "admin" });
  renderWithProviders(<RecentUsers />, { manager });
  return userEvent.setup();
}

describe("RecentUsers", () => {
  it("asks for the newest ten accounts and lists them", async () => {
    let asked = "";
    server.use(
      http.get(USERS, ({ request }) => {
        asked = new URL(request.url).search;
        return HttpResponse.json(
          page([
            account("rohan.joshi@vnsgu.ac.in"),
            account("kavita.joshi@vnsgu.ac.in", { is_active: false }),
          ]),
        );
      }),
    );
    await setup();

    const row = (await screen.findByText("rohan.joshi@vnsgu.ac.in")).closest("tr");
    expect(asked).toBe("?limit=10&offset=0&order=newest");
    expect(within(row as HTMLElement).getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Disabled")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All users" })).toHaveAttribute("href", "/users");
  });

  it("says so when there are no accounts", async () => {
    server.use(http.get(USERS, () => HttpResponse.json(page([]))));
    await setup();

    expect(await screen.findByText("No accounts yet.")).toBeInTheDocument();
  });

  it("says it couldn't load them and retries", async () => {
    let broken = true;
    server.use(
      http.get(USERS, () =>
        broken
          ? HttpResponse.error()
          : HttpResponse.json(page([account("rohan.joshi@vnsgu.ac.in")])),
      ),
    );
    const user = await setup();
    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });

    broken = false;
    await user.click(retry);

    expect(await screen.findByText("rohan.joshi@vnsgu.ac.in")).toBeInTheDocument();
  });
});
