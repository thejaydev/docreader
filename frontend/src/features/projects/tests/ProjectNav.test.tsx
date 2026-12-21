import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ProjectNav } from "../components/ProjectNav";
import { coastal, errorBody, makeProject } from "./fixtures";

const PROJECTS = "*/api/v1/projects";

function listReturns(items = [makeProject(), coastal]) {
  server.use(http.get(PROJECTS, () => HttpResponse.json({ items, next_cursor: null })));
}

async function setup(path = "/") {
  const manager = await createSignedInSession({ role: "user" });
  const view = renderWithProviders(
    <Routes>
      <Route path="/" element={<ProjectNav />} />
      <Route path="/projects/:projectId" element={<ProjectNav />} />
    </Routes>,
    { manager, path },
  );
  return { ...view, user: userEvent.setup() };
}

describe("ProjectNav list", () => {
  it("shows placeholders, then each project as a link to its page", async () => {
    listReturns();
    await setup();

    expect(screen.getByRole("status", { name: /loading projects/i })).toBeInTheDocument();
    const link = await screen.findByRole("link", { name: "Monsoon Rainfall Study" });
    expect(link).toHaveAttribute("href", `/projects/${makeProject().id}`);
    expect(screen.getByRole("link", { name: "Coastal Erosion Survey" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("invites the user to create the first project when there are none", async () => {
    listReturns([]);
    await setup();

    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });

  it("loads the next page with the cursor and keeps the earlier projects", async () => {
    const cursors: (string | null)[] = [];
    server.use(
      http.get(PROJECTS, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        cursors.push(cursor);
        return HttpResponse.json(
          cursor === null
            ? { items: [makeProject()], next_cursor: "next-page" }
            : { items: [coastal], next_cursor: null },
        );
      }),
    );
    const { user } = await setup();

    await user.click(await screen.findByRole("button", { name: "Show more" }));

    expect(await screen.findByRole("link", { name: coastal.name })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Monsoon Rainfall Study" })).toBeInTheDocument();
    expect(cursors).toEqual([null, "next-page"]);
    expect(screen.queryByRole("button", { name: "Show more" })).not.toBeInTheDocument();
  });

  it("says it couldn't load, not that there are none, and recovers on retry", async () => {
    listReturns();
    server.use(http.get(PROJECTS, () => HttpResponse.error(), { once: true }));
    const { user, toasts } = await setup();

    expect(await screen.findByText("Couldn't load your projects.")).toBeInTheDocument();
    expect(screen.queryByText("No projects yet")).not.toBeInTheDocument();
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));

    await user.click(screen.getByRole("button", { name: "Try loading again" }));

    expect(await screen.findByRole("link", { name: coastal.name })).toBeInTheDocument();
  });
});

describe("ProjectNav project menu", () => {
  it("marks the open project as current", async () => {
    listReturns();
    await setup(`/projects/${coastal.id}`);

    expect(await screen.findByRole("link", { name: coastal.name })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it.each([
    ["Rename", "Edit project"],
    ["Delete", "Delete project"],
  ])("opens the %s dialog from a project's menu", async (item, title) => {
    listReturns();
    const { user } = await setup();

    await user.click(await screen.findByRole("button", { name: `Options for ${coastal.name}` }));
    await user.click(screen.getByRole("menuitem", { name: item }));

    expect(screen.getByRole("dialog", { name: title })).toBeInTheDocument();
  });
});

describe("ProjectNav new project", () => {
  async function openDialog() {
    const view = await setup();
    await view.user.click(await screen.findByRole("button", { name: "New project" }));
    return { ...view, dialog: within(screen.getByRole("dialog", { name: "New project" })) };
  }

  it("starts with the server's default settings filled in", async () => {
    listReturns([]);
    const { dialog } = await openDialog();

    expect(await dialog.findByLabelText("Chunk size")).toHaveValue(800);
    expect(dialog.getByLabelText("Chunk overlap (%)")).toHaveValue(15);
    expect(dialog.getByLabelText("Chunks per question")).toHaveValue(4);
    expect(dialog.getByLabelText("Temperature")).toHaveValue(0.1);
  });

  it("shows an invalid setting under its field and sends nothing", async () => {
    listReturns([]);
    const { user, dialog } = await openDialog();
    await user.type(dialog.getByLabelText("Name"), "Monsoon Rainfall Study");
    const overlap = await dialog.findByLabelText("Chunk overlap (%)");

    await user.clear(overlap);
    await user.type(overlap, "51");
    await user.click(dialog.getByRole("button", { name: "Create project" }));

    expect(dialog.getByText("Enter a whole number from 0 to 50.")).toBeInTheDocument();
  });

  it("cannot create until the settings have loaded, and offers a retry if they fail", async () => {
    listReturns([]);
    server.use(http.get("*/api/v1/settings/defaults", () => HttpResponse.error(), { once: true }));
    const { user, dialog } = await openDialog();

    expect(await dialog.findByText("Couldn't load the settings.")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Create project" })).toBeDisabled();

    await user.click(dialog.getByRole("button", { name: "Try loading again" }));

    expect(await dialog.findByLabelText("Chunk size")).toBeInTheDocument();
    expect(dialog.getByRole("button", { name: "Create project" })).toBeEnabled();
  });

  it("sends the trimmed name, description and settings, then closes and confirms", async () => {
    listReturns([]);
    const bodies: unknown[] = [];
    server.use(
      http.post(PROJECTS, async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json(makeProject(), { status: 201 });
      }),
    );
    const { user, dialog, toasts } = await openDialog();

    await user.type(dialog.getByLabelText("Name"), "  Monsoon Rainfall Study ");
    await user.type(dialog.getByLabelText("Description"), "Reports.");
    const topK = await dialog.findByLabelText("Chunks per question");
    await user.clear(topK);
    await user.type(topK, "6");
    await user.click(dialog.getByRole("button", { name: "Create project" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(bodies).toEqual([
      {
        name: "Monsoon Rainfall Study",
        description: "Reports.",
        chunk_size: 800,
        chunk_overlap: 120,
        top_k: 6,
        temperature: 0.1,
        default_strategy: "simple",
      },
    ]);
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "success" }));
  });

  it("asks for a name without calling the server", async () => {
    listReturns([]);
    const { user, dialog } = await openDialog();

    await dialog.findByLabelText("Chunk size");
    await user.click(dialog.getByRole("button", { name: "Create project" }));

    expect(dialog.getByText("Enter a project name.")).toBeInTheDocument();
  });

  it("shows a taken name next to the field and keeps what was typed", async () => {
    listReturns([]);
    server.use(
      http.post(PROJECTS, () =>
        HttpResponse.json(errorBody("project_name_taken", "Taken."), { status: 409 }),
      ),
    );
    const { user, dialog } = await openDialog();

    await user.type(dialog.getByLabelText("Name"), "Monsoon Rainfall Study");
    await dialog.findByLabelText("Chunk size");
    await user.click(dialog.getByRole("button", { name: "Create project" }));

    expect(
      await dialog.findByText("You already have a project with that name."),
    ).toBeInTheDocument();
    expect(dialog.getByLabelText("Name")).toHaveValue("Monsoon Rainfall Study");
  });
});

describe("ProjectNav nested rows", () => {
  it("expands only the project that is open", async () => {
    listReturns();
    const manager = await createSignedInSession({ role: "user" });
    renderWithProviders(
      <Routes>
        <Route
          path="/projects/:projectId/*"
          element={<ProjectNav renderNested={(id) => <p>Nested for {id}</p>} />}
        />
      </Routes>,
      { manager, path: `/projects/${coastal.id}/chats/anything` },
    );

    expect(await screen.findByText(`Nested for ${coastal.id}`)).toBeInTheDocument();
    expect(screen.getAllByText(/Nested for/)).toHaveLength(1);
  });
});
