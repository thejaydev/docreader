import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { AdminOverview } from "../components/AdminOverview";

const STATS = "*/api/v1/admin/stats";
const totals = { users: 12, active_users: 10, admins: 2, documents: 34 };

async function setup() {
  const manager = await createSignedInSession({ role: "admin" });
  renderWithProviders(<AdminOverview />, { manager });
  return userEvent.setup();
}

const figure = (label: string) => screen.getByText(label).parentElement;

describe("AdminOverview", () => {
  it("shows the totals across all accounts", async () => {
    server.use(http.get(STATS, () => HttpResponse.json(totals)));
    await setup();

    await screen.findByText("34");
    expect(figure("Users")).toHaveTextContent("12");
    expect(figure("Active")).toHaveTextContent("10");
    expect(figure("Admins")).toHaveTextContent("2");
    expect(figure("Documents")).toHaveTextContent("34");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("shows placeholders while counting", async () => {
    server.use(http.get(STATS, () => HttpResponse.json(totals)));
    await setup();

    expect(screen.getByRole("status", { name: /loading totals/i })).toBeInTheDocument();
    await screen.findByText("34");
    expect(screen.queryByRole("status", { name: /loading totals/i })).not.toBeInTheDocument();
  });

  it.each([
    ["a failed request", () => HttpResponse.error()],
    ["a malformed answer", () => HttpResponse.json({ users: "many" })],
  ])("says it couldn't count after %s and retries", async (_, fail) => {
    let broken = true;
    server.use(http.get(STATS, () => (broken ? fail() : HttpResponse.json(totals))));
    const user = await setup();

    const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 4000 });
    expect(screen.getByRole("alert")).toHaveTextContent(/couldn't load the totals/i);
    expect(screen.queryByText("0")).not.toBeInTheDocument();

    broken = false;
    await user.click(retry);

    expect(await screen.findByText("34")).toBeInTheDocument();
  });
});
