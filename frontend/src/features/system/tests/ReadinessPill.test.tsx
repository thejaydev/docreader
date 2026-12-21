import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { notReadyReport, readyReport } from "@/test/systemFixtures";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ReadinessPill } from "../components/ReadinessPill";

const READY = "*/api/v1/health/ready";

describe("ReadinessPill", () => {
  it("says it is checking first, then that the system is ready", async () => {
    server.use(http.get(READY, () => HttpResponse.json(readyReport)));

    renderWithProviders(<ReadinessPill />);

    expect(screen.getByRole("status")).toHaveTextContent(/checking/i);
    expect(await screen.findByText("System ready")).toBeInTheDocument();
  });

  it("says something needs attention when a check fails, even though the server answered 503", async () => {
    server.use(http.get(READY, () => HttpResponse.json(notReadyReport, { status: 503 })));

    renderWithProviders(<ReadinessPill />);

    expect(await screen.findByText("Not ready")).toBeInTheDocument();
  });

  it("says disconnected when the server cannot be reached", async () => {
    server.use(http.get(READY, () => HttpResponse.error()));

    renderWithProviders(<ReadinessPill />);

    expect(await screen.findByText("Disconnected")).toBeInTheDocument();
  });
});
