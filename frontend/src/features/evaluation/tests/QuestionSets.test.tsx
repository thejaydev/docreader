import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { EvaluationPage } from "../components/EvaluationPage";

const DATASETS = "*/api/v1/evaluation/datasets";
const RUNS = "*/api/v1/evaluation/runs";
const SET_ID = "7b0c3f7e-2f0a-4f43-9a55-0c2f6f1a9e10";

const builtin = {
  id: "field-handbook",
  title: "Coastal field programme handbook",
  description: "A made-up course handbook.",
  question_count: 20,
  page_count: null,
  approved: true,
  builtin: true,
};

const draft = {
  id: SET_ID,
  title: "Week two notes",
  description: "Uploaded PDF, 3 pages.",
  question_count: 1,
  page_count: 3,
  approved: false,
  builtin: false,
};

const question = {
  id: "q01",
  question: "When is the tide gauge read?",
  reference: "The tide gauge is read at seven.",
  reference_pages: [1],
  category: "uploaded",
  smoke: false,
  unanswerable: false,
};

function serve(set: object = draft, cases: object[] = [question]) {
  server.use(
    http.get(DATASETS, () => HttpResponse.json({ items: [builtin, set] })),
    http.get(`${DATASETS}/${SET_ID}`, () => HttpResponse.json({ ...set, cases })),
    http.get(RUNS, () => HttpResponse.json({ items: [] })),
  );
}

async function setup(path = "/evaluation") {
  const manager = await createSignedInSession({ role: "admin" });
  const view = renderWithProviders(<EvaluationPage />, { manager, path });
  return { ...view, user: userEvent.setup() };
}

const review = () => setup(`/evaluation?set=${SET_ID}`);
const sets = () => screen.findByRole("table", { name: /question sets/i });
const pdf = new File(["%PDF-1.7"], "tide notes.pdf", { type: "application/pdf" });

beforeEach(() => {
  serve();
});

describe("question sets", () => {
  it("lists built-in and uploaded sets with their state", async () => {
    await setup();

    const table = await sets();
    expect(table).toHaveTextContent("built in");
    expect(table).toHaveTextContent("draft");
    expect(
      within(table).getByRole("button", { name: "Delete Week two notes" }),
    ).toBeInTheDocument();
    expect(
      within(table).queryByRole("button", { name: /delete coastal/i }),
    ).not.toBeInTheDocument();
  });

  it("offers only approved sets to run", async () => {
    await setup();

    await screen.findByRole("option", { name: builtin.title });
    expect(screen.queryByRole("option", { name: draft.title })).not.toBeInTheDocument();
  });

  it("uploads a PDF with its title and opens the new set", async () => {
    let sent: FormData | undefined;
    server.use(
      http.post(DATASETS, async ({ request }) => {
        sent = await request.formData();
        return HttpResponse.json({ ...draft, cases: [] }, { status: 201 });
      }),
    );
    const { user } = await setup();
    await user.click(await screen.findByRole("button", { name: "Upload PDF" }));
    const dialog = await screen.findByRole("dialog");

    await user.upload(within(dialog).getByLabelText("PDF file"), pdf);
    await user.type(within(dialog).getByLabelText("Title (optional)"), "Week two");
    await user.click(within(dialog).getByRole("button", { name: "Upload" }));

    await waitFor(() => {
      expect(sent?.get("title")).toBe("Week two");
    });
    expect(await screen.findByRole("heading", { name: /week two notes/i })).toBeInTheDocument();
  });

  it("keeps the dialog open and says why a file was refused", async () => {
    server.use(
      http.post(DATASETS, () =>
        HttpResponse.json(
          { code: "no_text", message: "The PDF has no text to read.", trace_id: "e1" },
          { status: 422 },
        ),
      ),
    );
    const { user } = await setup();
    await user.click(await screen.findByRole("button", { name: "Upload PDF" }));
    const dialog = await screen.findByRole("dialog");
    await user.upload(within(dialog).getByLabelText("PDF file"), pdf);

    await user.click(within(dialog).getByRole("button", { name: "Upload" }));

    expect(await within(dialog).findByText("The PDF has no text to read.")).toBeInTheDocument();
  });

  it("asks for a file before uploading", async () => {
    const { user } = await setup();
    await user.click(await screen.findByRole("button", { name: "Upload PDF" }));

    await user.click(await screen.findByRole("button", { name: "Upload" }));

    expect(await screen.findByText("Choose a PDF file.")).toBeInTheDocument();
  });

  it("deletes a set only after confirming", async () => {
    let deleted = false;
    server.use(
      http.delete(`${DATASETS}/${SET_ID}`, () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await setup();

    await user.click(await screen.findByRole("button", { name: "Delete Week two notes" }));
    expect(deleted).toBe(false);
    await user.click(await screen.findByRole("button", { name: "Delete set" }));

    await waitFor(() => {
      expect(deleted).toBe(true);
    });
  });
});

describe("reviewing a set", () => {
  it("adds a question with its answer and pages", async () => {
    let sent: unknown;
    server.use(
      http.post(`${DATASETS}/${SET_ID}/cases`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(question, { status: 201 });
      }),
    );
    const { user } = await review();
    await user.click(await screen.findByRole("button", { name: "Add question" }));
    const dialog = await screen.findByRole("dialog");

    await user.type(within(dialog).getByLabelText("Question"), "What is labelled?");
    await user.type(within(dialog).getByLabelText("Expected answer"), "Sample bags.");
    await user.type(within(dialog).getByLabelText("Answer pages"), "3, 1");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(sent).toEqual({
        question: "What is labelled?",
        reference: "Sample bags.",
        reference_pages: [3, 1],
        unanswerable: false,
      });
    });
  });

  it("adds a question the document does not answer, without pages", async () => {
    let sent: unknown;
    server.use(
      http.post(`${DATASETS}/${SET_ID}/cases`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(question, { status: 201 });
      }),
    );
    const { user } = await review();
    await user.click(await screen.findByRole("button", { name: "Add question" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Question"), "What is the fee?");
    await user.type(within(dialog).getByLabelText("Expected answer"), "No fee is stated.");

    await user.click(within(dialog).getByRole("checkbox", { name: /does not answer/i }));
    expect(within(dialog).queryByLabelText("Answer pages")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(sent).toMatchObject({ unanswerable: true, reference_pages: [] });
    });
  });

  it.each(["", "4", "0", "one"])("refuses the answer pages %j", async (pages) => {
    const { user } = await review();
    await user.click(await screen.findByRole("button", { name: "Add question" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Question"), "What?");
    await user.type(within(dialog).getByLabelText("Expected answer"), "That.");
    if (pages !== "") await user.type(within(dialog).getByLabelText("Answer pages"), pages);

    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    expect(await within(dialog).findByText(/page numbers from 1 to 3/i)).toBeInTheDocument();
  });

  it("edits a question starting from what it says now", async () => {
    let sent: unknown;
    server.use(
      http.patch(`${DATASETS}/${SET_ID}/cases/q01`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(question);
      }),
    );
    const { user } = await review();

    await user.click(await screen.findByRole("button", { name: "Edit q01" }));
    const dialog = await screen.findByRole("dialog");
    const field = within(dialog).getByLabelText("Question");
    expect(field).toHaveValue(question.question);
    await user.clear(field);
    await user.type(field, "What time?");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(sent).toMatchObject({ question: "What time?", reference_pages: [1] });
    });
  });

  it("removes a question after confirming", async () => {
    let removed = false;
    server.use(
      http.delete(`${DATASETS}/${SET_ID}/cases/q01`, () => {
        removed = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await review();

    await user.click(await screen.findByRole("button", { name: "Remove q01" }));
    await user.click(await screen.findByRole("button", { name: "Remove question" }));

    await waitFor(() => {
      expect(removed).toBe(true);
    });
  });

  it("approves after saying the questions will be locked", async () => {
    let approved = false;
    server.use(
      http.post(`${DATASETS}/${SET_ID}/approve`, () => {
        approved = true;
        return HttpResponse.json({ ...draft, approved: true, cases: [question] });
      }),
    );
    const { user } = await review();

    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent(/can't be changed/i);
    await user.click(screen.getByRole("button", { name: "Approve set" }));

    await waitFor(() => {
      expect(approved).toBe(true);
    });
  });

  it("cannot approve an empty set", async () => {
    serve(draft, []);
    await review();

    expect(await screen.findByRole("button", { name: "Approve" })).toBeDisabled();
    expect(screen.getByText("No questions yet.")).toBeInTheDocument();
  });

  it("shows an approved set without any way to change it", async () => {
    serve({ ...draft, approved: true });
    await review();

    expect(await screen.findByText(question.reference)).toBeInTheDocument();
    for (const name of ["Add question", "Approve", "Edit q01", "Remove q01"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });
});
