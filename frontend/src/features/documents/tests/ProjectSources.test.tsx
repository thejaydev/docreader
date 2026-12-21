import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ProjectSources } from "../components/ProjectSources";
import { TestRetrievalDialog } from "../components/TestRetrievalDialog";
import type { ProjectDocument } from "../schemas";
import { makeDocument, scanned } from "./fixtures";

const PROJECT_ID = "c2a7e4b1-93d5-4f68-8a1c-5e0b7d2f9a34";
const LIST = `*/api/v1/projects/${PROJECT_ID}/documents`;
const UPLOAD = "*/api/v1/documents";
const document_ = makeDocument();

function serve(...pages: ProjectDocument[][]) {
  let call = 0;
  server.use(
    http.get(LIST, () => {
      const items = pages[Math.min(call, pages.length - 1)] ?? [];
      call += 1;
      return HttpResponse.json({ items, next_cursor: null });
    }),
  );
}

async function setup(ui = <ProjectSources projectId={PROJECT_ID} />) {
  const manager = await createSignedInSession({ role: "user" });
  const view = renderWithProviders(ui, { manager });
  return { ...view, user: userEvent.setup({ applyAccept: false }) };
}

function pdf(name: string, size = 1200) {
  const file = new File(["%PDF-1.7"], name, { type: "application/pdf" });
  Object.defineProperty(file, "size", { value: size });
  return file;
}

async function chooseFiles(user: ReturnType<typeof userEvent.setup>, ...files: File[]) {
  await user.click(await screen.findByRole("button", { name: "Add sources" }));
  const dialog = within(screen.getByRole("dialog", { name: "Add sources" }));
  await user.upload(await dialog.findByLabelText("Choose PDF files"), files);
  return dialog;
}

async function choose(user: ReturnType<typeof userEvent.setup>, item: string) {
  await user.click(await screen.findByRole("button", { name: `Options for ${document_.name}` }));
  await user.click(await screen.findByRole("menuitem", { name: item }));
}

describe("ProjectSources", () => {
  it("invites the first upload when there are no sources", async () => {
    serve([]);
    await setup();

    expect(await screen.findByText("Add sources to this project")).toBeInTheDocument();
  });

  it("shows each source with its pages and state", async () => {
    serve([
      document_,
      scanned,
      makeDocument({
        id: "c3a6e1b4-8d5a-4c09-9e37-0a4f2b9d6c83",
        name: "survey.pdf",
        index_status: "indexing",
        status: "indexing",
        indexed_pages: 4,
      }),
      makeDocument({
        id: "d4b7f2c5-9e6b-4d1a-8f48-1b5a3c0e7d94",
        name: "notes.pdf",
        index_status: "needs_reindex",
      }),
    ]);
    await setup();

    expect(await screen.findByText("Ready")).toBeInTheDocument();
    expect(screen.getByText("Indexing 4 of 12 pages")).toBeInTheDocument();
    expect(screen.getByText(/no readable text/i)).toBeInTheDocument();
    expect(screen.getByText("Needs re-index")).toBeInTheDocument();
  });

  it("says loading failed, not that there are no sources, and retries", async () => {
    server.use(http.get(LIST, () => new HttpResponse(null, { status: 500 })));
    const { user } = await setup();
    await screen.findByText("Couldn't load the sources.");
    expect(screen.queryByText("Add sources to this project")).not.toBeInTheDocument();
    serve([document_]);

    await user.click(screen.getByRole("button", { name: "Try loading again" }));

    expect(await screen.findByText(document_.name)).toBeInTheDocument();
  });

  it("keeps checking while a source is indexing", { timeout: 15_000 }, async () => {
    serve([makeDocument({ index_status: "indexing", indexed_pages: 0 })], [document_]);
    await setup();
    await screen.findByText("Indexing 0 of 12 pages");

    expect(await screen.findByText("Ready", {}, { timeout: 8000 })).toBeInTheDocument();
  });

  it("uploads a chosen file into the project and lists it", async () => {
    serve([], [document_]);
    let uploads = 0;
    server.use(
      http.post(UPLOAD, () => {
        uploads += 1;
        return HttpResponse.json({ document: document_, job: null }, { status: 202 });
      }),
    );
    const { user } = await setup();

    const dialog = await chooseFiles(user, pdf("monsoon-2025.pdf"));

    expect(await dialog.findByText("Added")).toBeInTheDocument();
    expect(uploads).toBe(1);
    await user.click(dialog.getByRole("button", { name: "Done" }));
    expect(await screen.findByText(document_.name)).toBeInTheDocument();
  });

  it.each([
    [pdf("field-notes.docx"), "Only PDF files can be added."],
    [pdf("atlas.pdf", 21 * 1024 * 1024), "Larger than 20 MB."],
  ])("refuses an unsuitable file without sending it", async (file, message) => {
    serve([]);
    const { user } = await setup();

    const dialog = await chooseFiles(user, file);

    expect(await dialog.findByText(message)).toBeInTheDocument();
  });

  it("shows the server's reason beside the file it refused", async () => {
    serve([]);
    server.use(
      http.post(UPLOAD, () =>
        HttpResponse.json(
          { code: "encrypted_pdf", message: "Password-protected.", trace_id: "b7e2" },
          { status: 422 },
        ),
      ),
    );
    const { user } = await setup();

    const dialog = await chooseFiles(user, pdf("locked.pdf"));

    expect(await dialog.findByText("Password-protected.")).toBeInTheDocument();
  });

  it("re-indexes a source that needs it", async () => {
    serve([makeDocument({ index_status: "needs_reindex" })]);
    const bodies: unknown[] = [];
    server.use(
      http.post(`${UPLOAD}/${document_.id}/index`, async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ document: document_, job: null }, { status: 202 });
      }),
    );
    const { user } = await setup();

    await choose(user, "Re-index");

    await waitFor(() => {
      expect(bodies).toEqual([{ project_id: PROJECT_ID }]);
    });
  });

  it("removes a source from the project without deleting it", async () => {
    serve([document_], []);
    let removed = 0;
    server.use(
      http.delete(`${LIST}/${document_.id}`, () => {
        removed += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await setup();

    await choose(user, "Remove from project");

    expect(await screen.findByText("Add sources to this project")).toBeInTheDocument();
    expect(removed).toBe(1);
  });

  it("deletes a source only after confirming", async () => {
    serve([document_], []);
    let deletes = 0;
    server.use(
      http.delete(`${UPLOAD}/${document_.id}`, () => {
        deletes += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await setup();
    await choose(user, "Delete");
    const dialog = within(screen.getByRole("dialog", { name: "Delete source" }));
    expect(deletes).toBe(0);

    await user.click(dialog.getByRole("button", { name: "Delete source" }));

    expect(await screen.findByText("Add sources to this project")).toBeInTheDocument();
    expect(deletes).toBe(1);
  });
});

describe("TestRetrievalDialog", () => {
  const SEARCH = `*/api/v1/projects/${PROJECT_ID}/search`;

  async function ask(results: unknown[]) {
    server.use(http.post(SEARCH, () => HttpResponse.json({ results })));
    const view = await setup(
      <TestRetrievalDialog
        projectId={PROJECT_ID}
        defaultStrategy="simple"
        onClose={() => undefined}
      />,
    );
    await view.user.type(screen.getByLabelText("Question"), "Which beach is eroding?");
    await view.user.click(screen.getByRole("button", { name: "Search" }));
  }

  it("lists the matching chunks with page and distance", async () => {
    await ask([
      {
        document_id: document_.id,
        document_name: document_.name,
        page: 2,
        text: "Coastal erosion near Dumas beach.",
        distance: 0.4312,
        semantic_rank: 1,
        keyword_rank: null,
        rerank_score: null,
      },
    ]);

    expect(await screen.findByText("Coastal erosion near Dumas beach.")).toBeInTheDocument();
    expect(screen.getByText(/page 2 · distance 0\.431/i)).toBeInTheDocument();
  });

  it("shows a whole page the agent read, which has no distance", async () => {
    await ask([
      {
        document_id: document_.id,
        document_name: document_.name,
        page: 3,
        text: "The whole of page three.",
        distance: null,
        semantic_rank: null,
        keyword_rank: null,
        rerank_score: null,
      },
    ]);

    expect(await screen.findByText("The whole of page three.")).toBeInTheDocument();
    expect(screen.getByText(/page 3 · read whole/i)).toBeInTheDocument();
  });

  describe("with Graph RAG", () => {
    const hit = {
      document_id: document_.id,
      document_name: document_.name,
      page: 2,
      text: "Coastal Ecology requires Marine Biology.",
      distance: null,
      semantic_rank: null,
      keyword_rank: null,
      rerank_score: null,
    };

    async function askGraph(graph: unknown, results: unknown[]) {
      server.use(http.post(SEARCH, () => HttpResponse.json({ results, graph })));
      const view = await setup(
        <TestRetrievalDialog
          projectId={PROJECT_ID}
          defaultStrategy="graph"
          onClose={() => undefined}
        />,
      );
      await view.user.type(screen.getByLabelText("Question"), "What comes before Coastal Ecology?");
      await view.user.click(screen.getByRole("button", { name: "Search" }));
    }

    it("shows the entities found and the path walked above the passages", async () => {
      await askGraph(
        {
          seeds: ["Coastal Ecology"],
          nodes: [],
          edges: [
            {
              source: "Coastal Ecology",
              relation: "requires",
              target: "Marine Biology",
              document_name: document_.name,
              page: 2,
              quote: "Coastal Ecology requires Marine Biology.",
              hops: 1,
            },
          ],
        },
        [hit],
      );

      expect(await screen.findByText("Found in the question: Coastal Ecology")).toBeInTheDocument();
      expect(
        screen.getByText("Coastal Ecology —requires→ Marine Biology · 1 step"),
      ).toBeInTheDocument();
      expect(screen.getByText(/page 2 · found through the graph/i)).toBeInTheDocument();
      expect(screen.queryByText(/read whole/i)).not.toBeInTheDocument();
    });

    it("says when no entity in the question matches the graph", async () => {
      await askGraph({ seeds: [], nodes: [], edges: [] }, []);

      expect(
        await screen.findByText("No entity in this question matches the graph."),
      ).toBeInTheDocument();
    });
  });

  it("lists what the agent did above what it found", async () => {
    server.use(
      http.post(SEARCH, () =>
        HttpResponse.json({
          results: [],
          steps: [
            {
              number: 1,
              action: "search",
              input: "programme coordinator",
              result: "0 new passages",
              seconds: 0.3,
            },
          ],
        }),
      ),
    );
    const view = await setup(
      <TestRetrievalDialog
        projectId={PROJECT_ID}
        defaultStrategy="agentic"
        onClose={() => undefined}
      />,
    );
    await view.user.type(screen.getByLabelText("Question"), "Who coordinates it?");
    await view.user.click(screen.getByRole("button", { name: "Search" }));

    expect(await screen.findByRole("list", { name: "What the agent did" })).toHaveTextContent(
      "Searched “programme coordinator” · 0 new passages",
    );
  });

  it("searches with the chosen strategy and says which search found each chunk", async () => {
    let sent: unknown;
    server.use(
      http.post(SEARCH, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({
          results: [
            {
              document_id: document_.id,
              document_name: document_.name,
              page: 6,
              text: "Equipment is issued by the laboratory assistant.",
              distance: 0.71,
              semantic_rank: null,
              keyword_rank: 1,
              rerank_score: 0.87,
            },
          ],
        });
      }),
    );
    const { user } = await setup(
      <TestRetrievalDialog
        projectId={PROJECT_ID}
        defaultStrategy="simple"
        onClose={() => undefined}
      />,
    );
    await screen.findByRole("option", { name: "Hybrid RAG" });
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Retrieval strategy" }),
      "hybrid",
    );
    await user.type(screen.getByLabelText("Question"), "Who issues equipment?");
    await user.click(screen.getByRole("button", { name: "Search" }));

    expect(
      await screen.findByText(/meaning not found · keyword #1 · rerank 0\.87/i),
    ).toBeInTheDocument();
    expect(sent).toEqual({ query: "Who issues equipment?", strategy: "hybrid" });
  });

  it("says when nothing is searchable", async () => {
    await ask([]);

    expect(await screen.findByText(/no matching chunks/i)).toBeInTheDocument();
  });
});
