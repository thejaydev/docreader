import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { GraphPanel } from "../components/GraphPanel";
import type { GraphStatus } from "../schemas";
import { makeBuild, makeRelation, makeStatus, notBuilt } from "./fixtures";

const PROJECT_ID = "c2a7e4b1-93d5-4f68-8a1c-5e0b7d2f9a34";
const GRAPH = `*/api/v1/projects/${PROJECT_ID}/graph`;

function serve(...statuses: GraphStatus[]) {
  let call = 0;
  server.use(
    http.get(GRAPH, () => {
      const status = statuses[Math.min(call, statuses.length - 1)];
      call += 1;
      return HttpResponse.json(status);
    }),
  );
}

async function setup() {
  const manager = await createSignedInSession({ role: "user" });
  const view = renderWithProviders(<GraphPanel projectId={PROJECT_ID} />, { manager });
  return { ...view, user: userEvent.setup() };
}

const building = makeStatus({
  status: "running",
  usable: false,
  build: makeBuild({
    state: "running",
    chunk_done: 14,
    entity_count: 0,
    relation_count: 0,
    finished_at: null,
  }),
});

describe("GraphPanel", () => {
  it("offers to build when there is no graph yet", async () => {
    serve(notBuilt);
    await setup();

    expect(await screen.findByText(/Not built/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Build graph" })).toBeEnabled();
  });

  it("starts a build and shows its progress", async () => {
    let started = 0;
    server.use(
      http.post(GRAPH, () => {
        started += 1;
        return HttpResponse.json(building.build, { status: 202 });
      }),
    );
    serve(notBuilt, building);
    const { user } = await setup();

    await user.click(await screen.findByRole("button", { name: "Build graph" }));

    expect(await screen.findByText("Reading passage 14 of 52")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Graph build" })).toHaveAttribute(
      "aria-valuenow",
      "14",
    );
    expect(screen.getByRole("button", { name: "Building…" })).toBeDisabled();
    expect(started).toBe(1);
  });

  it("keeps polling while a build runs and shows the result when it ends", async () => {
    serve(building, makeStatus());
    await setup();

    expect(await screen.findByText("Reading passage 14 of 52")).toBeInTheDocument();
    expect(
      await screen.findByText(/44 relationships/, undefined, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("shows the counts and what was left out of a finished graph", async () => {
    serve(makeStatus());
    await setup();

    expect(await screen.findByText(/52 passages read/)).toBeInTheDocument();
    expect(screen.getByText(/31 entities/)).toBeInTheDocument();
    expect(screen.getByText(/44 relationships/)).toBeInTheDocument();
    expect(screen.getByText(/qwen2.5:7b/)).toBeInTheDocument();
    expect(
      screen.getByText(
        "Left out: 2 unknown type, 3 end not listed, 1 quote not found, 1 unreadable",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Sources changed/)).not.toBeInTheDocument();
  });

  it("says nothing was left out when every reply checked out", async () => {
    serve(
      makeStatus({
        build: makeBuild({ dropped_type: 0, dropped_ends: 0, dropped_quote: 0, unreadable: 0 }),
      }),
    );
    await setup();

    expect(await screen.findByText("Nothing was left out.")).toBeInTheDocument();
  });

  it("warns when the sources changed and rebuilds on request", async () => {
    let started = 0;
    server.use(
      http.post(GRAPH, () => {
        started += 1;
        return HttpResponse.json(building.build, { status: 202 });
      }),
    );
    serve(makeStatus({ out_of_date: true }));
    const { user } = await setup();

    expect(
      await screen.findByText(/Sources changed since this graph was built/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rebuild" }));

    expect(started).toBe(1);
  });

  it("explains a failed rebuild and says the old graph is still used", async () => {
    serve(
      makeStatus({
        status: "failed",
        build: makeBuild({
          state: "failed",
          error_code: "model_unavailable",
          error_message: "The model is not responding. Check that Ollama is running.",
        }),
      }),
    );
    await setup();

    expect(await screen.findByText(/Check that Ollama is running/)).toBeInTheDocument();
    expect(screen.getByText("The last finished graph is still used.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeEnabled();
  });

  it("does not claim an old graph exists when the first build failed", async () => {
    serve(
      makeStatus({
        status: "failed",
        usable: false,
        build: makeBuild({
          state: "failed",
          error_code: "no_relations",
          error_message: "No relationships were found in these sources.",
        }),
      }),
    );
    await setup();

    expect(await screen.findByText(/No relationships were found/)).toBeInTheDocument();
    expect(screen.queryByText(/still used/)).not.toBeInTheDocument();
  });

  it("shows the server's reason when a build cannot start", async () => {
    server.use(
      http.post(GRAPH, () =>
        HttpResponse.json(
          { code: "no_sources", message: "Add a ready source first.", trace_id: "e41a" },
          { status: 409 },
        ),
      ),
    );
    serve(notBuilt);
    const { user, toasts } = await setup();

    await user.click(await screen.findByRole("button", { name: "Build graph" }));

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({ kind: "error", message: "Add a ready source first." }),
      );
    });
  });

  it("offers a retry when the status cannot be loaded", async () => {
    server.use(
      http.get(GRAPH, () => HttpResponse.json({ code: "x", message: "Down." }, { status: 500 })),
    );
    await setup();

    expect(await screen.findByText("Couldn't load the knowledge graph.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try loading again" })).toBeInTheDocument();
  });

  it("shows a placeholder while loading", async () => {
    server.use(http.get(GRAPH, () => new Promise(() => undefined)));
    await setup();

    expect(
      await screen.findByRole("status", { name: "Loading knowledge graph" }),
    ).toBeInTheDocument();
  });

  describe("relationships", () => {
    const RELATIONS = `${GRAPH}/relations`;

    it("lists what the graph holds with the sentence each came from", async () => {
      server.use(
        http.get(RELATIONS, () =>
          HttpResponse.json({ items: [makeRelation()], next_cursor: null }),
        ),
      );
      serve(makeStatus());
      const { user } = await setup();

      await user.click(await screen.findByRole("button", { name: "Show relationships" }));

      expect(
        await screen.findByText("Coastal Ecology —requires→ Marine Biology"),
      ).toBeInTheDocument();
      expect(screen.getByText("course-catalogue.pdf · page 2")).toBeInTheDocument();
      expect(screen.getByText("“Coastal Ecology requires Marine Biology.”")).toBeInTheDocument();
    });

    it("loads the next page on request", async () => {
      server.use(
        http.get(RELATIONS, ({ request }) => {
          const second = new URL(request.url).searchParams.has("cursor");
          return HttpResponse.json(
            second
              ? {
                  items: [
                    makeRelation({
                      id: "0b6d2e84-91a7-4c35-8f1e-3d5a7c9e1b20",
                      target_name: "Introductory Chemistry",
                      source_name: "Marine Biology",
                    }),
                  ],
                  next_cursor: null,
                }
              : { items: [makeRelation()], next_cursor: "page-2" },
          );
        }),
      );
      serve(makeStatus());
      const { user } = await setup();
      await user.click(await screen.findByRole("button", { name: "Show relationships" }));

      await user.click(await screen.findByRole("button", { name: "Show more" }));

      expect(
        await screen.findByText("Marine Biology —requires→ Introductory Chemistry"),
      ).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
    });

    it("is not offered while there is no finished graph", async () => {
      serve(notBuilt);
      await setup();

      await screen.findByText(/Not built/);
      expect(screen.queryByRole("button", { name: "Show relationships" })).not.toBeInTheDocument();
    });
  });
});
