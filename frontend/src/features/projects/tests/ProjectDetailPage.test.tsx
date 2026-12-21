import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ProjectDetailPage } from "../components/ProjectDetailPage";
import { defaults, errorBody, makeProject, settings } from "./fixtures";

const project = makeProject();
const PROJECT = `*/api/v1/projects/${project.id}`;
const SETTINGS = `${PROJECT}/settings`;

function serve() {
  server.use(
    http.get(PROJECT, () => HttpResponse.json(project)),
    http.get(SETTINGS, () => HttpResponse.json(settings)),
    http.get("*/api/v1/settings/defaults", () => HttpResponse.json(defaults)),
  );
}

async function setup(path = `/projects/${project.id}`) {
  const manager = await createSignedInSession({ role: "user" });
  const view = renderWithProviders(
    <Routes>
      <Route path="/" element={<p>Dashboard page</p>} />
      <Route
        path="/projects/:projectId"
        element={
          <ProjectDetailPage
            renderChats={() => <p>Chats panel</p>}
            renderSources={() => <p>Sources panel</p>}
            renderRetrieval={() => null}
          />
        }
      />
    </Routes>,
    { manager, path },
  );
  return { ...view, user: userEvent.setup() };
}

async function openSettings(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Settings" }));
  const dialog = within(screen.getByRole("dialog", { name: "Project settings" }));
  await dialog.findByLabelText("Chunk size");
  return dialog;
}

function recordPatches() {
  const sent: { project: unknown[]; settings: unknown[] } = { project: [], settings: [] };
  server.use(
    http.patch(PROJECT, async ({ request }) => {
      sent.project.push(await request.json());
      return HttpResponse.json(project);
    }),
    http.patch(SETTINGS, async ({ request }) => {
      sent.settings.push(await request.json());
      return HttpResponse.json(settings);
    }),
  );
  return sent;
}

describe("ProjectDetailPage", () => {
  it("shows the title and description over the chats", async () => {
    serve();
    await setup();

    expect(await screen.findByRole("heading", { name: project.name })).toBeInTheDocument();
    expect(screen.getByText(project.description)).toBeInTheDocument();
    expect(screen.getByText("Chats panel")).toBeInTheDocument();
  });

  it("switches to the sources", async () => {
    serve();
    const { user } = await setup();

    await user.click(await screen.findByRole("tab", { name: "Sources" }));

    expect(screen.getByText("Sources panel")).toBeInTheDocument();
  });

  it("says the project doesn't exist, with a way back", async () => {
    server.use(
      http.get(PROJECT, () =>
        HttpResponse.json(errorBody("not_found", "No such project."), { status: 404 }),
      ),
    );
    await setup();

    expect(await screen.findByText("This project doesn't exist.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /dashboard/i })).toHaveAttribute("href", "/");
  });

  it("never sends a request for an address that is not a project ID", async () => {
    await setup("/projects/..%2Fusers");

    expect(screen.getByText("This project doesn't exist.")).toBeInTheDocument();
  });

  it("deletes only after confirming, then returns to the dashboard", async () => {
    serve();
    let deletes = 0;
    server.use(
      http.delete(PROJECT, () => {
        deletes += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await setup();
    await user.click(await screen.findByRole("button", { name: "Project options" }));
    await user.click(await screen.findByRole("menuitem", { name: "Delete project" }));
    const dialog = within(screen.getByRole("dialog", { name: "Delete project" }));
    expect(deletes).toBe(0);

    await user.click(dialog.getByRole("button", { name: "Delete project" }));

    expect(await screen.findByText("Dashboard page")).toBeInTheDocument();
    expect(deletes).toBe(1);
  });
});

describe("ProjectDetailPage settings dialog", () => {
  it("shows the current name and values", async () => {
    serve();
    const { user } = await setup();
    const dialog = await openSettings(user);

    expect(dialog.getByLabelText("Name")).toHaveValue(project.name);
    expect(dialog.getByLabelText("Chunk size")).toHaveValue(800);
    expect(dialog.getByLabelText("Chunk overlap (%)")).toHaveValue(15);
    expect(dialog.getByLabelText("Chunks per question")).toHaveValue(4);
    expect(dialog.getByLabelText("Temperature")).toHaveValue(0.1);
  });

  it.each([
    ["Name", "Monsoon 2026", [{ name: "Monsoon 2026" }], []],
    ["Chunks per question", "6", [], [{ top_k: 6 }]],
    ["Chunk overlap (%)", "25", [], [{ chunk_overlap: 200 }]],
    ["Chunk size", "600", [], [{ chunk_size: 600, chunk_overlap: 90 }]],
  ])("saves only what changed when %s is %s", async (label, value, details, values) => {
    serve();
    const sent = recordPatches();
    const { user } = await setup();
    const dialog = await openSettings(user);

    await user.clear(dialog.getByLabelText(label));
    await user.type(dialog.getByLabelText(label), value);
    await user.click(dialog.getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(sent).toEqual({ project: details, settings: values });
  });

  it.each([
    ["Chunk size", "199", "Enter a whole number from 200 to 2000."],
    ["Chunks per question", "2.5", "Enter a whole number from 1 to 10."],
    ["Temperature", "1.5", "Enter a number from 0 to 1."],
    ["Chunk overlap (%)", "51", "Enter a whole number from 0 to 50."],
  ])("rejects %s = %s before saving", async (label, value, message) => {
    serve();
    const { user } = await setup();
    const dialog = await openSettings(user);

    await user.clear(dialog.getByLabelText(label));
    await user.type(dialog.getByLabelText(label), value);
    await user.click(dialog.getByRole("button", { name: "Save changes" }));

    expect(dialog.getByText(message)).toBeInTheDocument();
  });
});
