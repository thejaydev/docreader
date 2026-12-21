import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";
import { configReport, modelsReport, notReadyReport, readyReport } from "@/test/systemFixtures";

import { SystemStatus } from "../components/SystemStatus";

const READY = "*/api/v1/health/ready";
const MODELS = "*/api/v1/models";
const CONFIG = "*/api/v1/config";

function serve(readiness: object = readyReport, status = 200) {
  server.use(
    http.get(READY, () => HttpResponse.json(readiness, { status })),
    http.get(MODELS, () => HttpResponse.json(modelsReport)),
    http.get(CONFIG, () => HttpResponse.json(configReport)),
  );
}

describe("SystemStatus", () => {
  it("lists every readiness check with its detail", async () => {
    serve();

    renderWithProviders(<SystemStatus />);

    const checks = await screen.findByRole("list", { name: "Readiness checks" });
    expect(within(checks).getAllByRole("listitem")).toHaveLength(6);
    expect(within(checks).getByText("schema 0002")).toBeInTheDocument();
  });

  it("shows the fix text for a failing check", async () => {
    serve(notReadyReport, 503);

    renderWithProviders(<SystemStatus />);

    expect(await screen.findByText("Start it with: ollama serve")).toBeInTheDocument();
    expect(screen.getByText("not reachable")).toBeInTheDocument();
  });

  it("shows each model and whether it is ready", async () => {
    serve();

    renderWithProviders(<SystemStatus />);

    const models = await screen.findByRole("list", { name: "Models" });
    expect(within(models).getByText("llama3.2:3b")).toBeInTheDocument();
    expect(within(models).getAllByText("Ready")).toHaveLength(2);
    expect(within(models).getByText("Missing")).toBeInTheDocument();
  });

  it("shows the non-sensitive settings", async () => {
    serve();

    renderWithProviders(<SystemStatus />);

    expect(await screen.findByText("1,048,576 bytes")).toBeInTheDocument();
    expect(screen.getByText("cpu")).toBeInTheDocument();
  });

  it("shows a loading skeleton while the checks run", () => {
    serve();

    renderWithProviders(<SystemStatus />);

    expect(screen.getByRole("status", { name: /loading system status/i })).toBeInTheDocument();
  });

  it("tells the user with a toast when the checks cannot be loaded, and retries", async () => {
    serve();
    server.use(http.get(READY, () => HttpResponse.error(), { once: true }));
    const { toasts } = renderWithProviders(<SystemStatus />);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    await userEvent.click(await screen.findByRole("button", { name: "Run checks again" }));

    expect(await screen.findByRole("list", { name: "Readiness checks" })).toBeInTheDocument();
  });

  it("runs the checks again from the refresh button", async () => {
    let calls = 0;
    server.use(
      http.get(READY, () => {
        calls += 1;
        return HttpResponse.json(readyReport);
      }),
      http.get(MODELS, () => HttpResponse.json(modelsReport)),
      http.get(CONFIG, () => HttpResponse.json(configReport)),
    );
    renderWithProviders(<SystemStatus />);
    await screen.findByRole("list", { name: "Readiness checks" });

    await userEvent.click(screen.getByRole("button", { name: "Run checks again" }));

    await waitFor(() => {
      expect(calls).toBe(2);
    });
  });
});
