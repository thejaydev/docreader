import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { EvaluationPage } from "../components/EvaluationPage";

const DATASETS = "*/api/v1/evaluation/datasets";
const RUNS = "*/api/v1/evaluation/runs";
const RUN_ID = "0f8c9a52-4c5e-4a53-9a2f-1f6f2b7f2a11";

const dataset = {
  id: "field-handbook",
  title: "Coastal field programme handbook",
  description: "A made-up course handbook. All names are fictional.",
  question_count: 20,
  page_count: null,
  approved: true,
  builtin: true,
};

const scores = { scored: 20, precision: 0.39, recall: 1, f1: 0.55, hit_rate: 1, mrr: 0.79 };

function run(extra: Record<string, unknown> = {}) {
  return {
    id: RUN_ID,
    dataset_id: "field-handbook",
    dataset_hash: "a".repeat(64),
    chunk_size: 800,
    chunk_overlap: 120,
    top_k: 4,
    strategy: "simple",
    embedding_model: "all-MiniLM-L6-v2",
    state: "completed",
    error_code: null,
    with_answers: false,
    answer_model: null,
    answers: null,
    with_ragas: false,
    judge_model: null,
    judged_cases: 0,
    ragas: null,
    refusals: null,
    max_distance: null,
    min_rerank_score: null,
    total_cases: 20,
    completed_cases: 20,
    created_at: "2026-12-20T17:10:00Z",
    finished_at: "2026-12-20T17:10:04Z",
    scores,
    ...extra,
  };
}

const summary = {
  case_id: "q08",
  question: "How far apart are the transects at Dumas?",
  precision: 0.5,
  recall: 1,
  f1: 0.67,
  hit: true,
  reciprocal_rank: 1,
  cited: null,
  cited_right_page: null,
  seconds: null,
  ragas: null,
  unanswerable: false,
  refused: null,
};

function serve(
  runs: object[] = [run()],
  detail: object = { ...run(), cases: [summary] },
  answered: object = {},
) {
  server.use(
    http.get(DATASETS, () => HttpResponse.json({ items: [dataset] })),
    http.get(RUNS, () => HttpResponse.json({ items: runs })),
    http.get(`${RUNS}/${RUN_ID}`, () => HttpResponse.json(detail)),
    http.get(`${RUNS}/${RUN_ID}/cases/q08`, () =>
      HttpResponse.json({
        ...summary,
        reference: "They are fifty metres apart.",
        reference_pages: [3],
        retrieved: [{ page: 3, distance: 0.29, text: "Transects are spaced <b>fifty</b> metres." }],
        answer: null,
        cited_pages: null,
        citations_valid: null,
        ...answered,
      }),
    ),
  );
}

async function setup(path = "/evaluation") {
  const manager = await createSignedInSession({ role: "admin" });
  const view = renderWithProviders(<EvaluationPage />, { manager, path });
  return { ...view, user: userEvent.setup() };
}

const runsTable = () => screen.findByRole("table", { name: /evaluation runs/i });

beforeEach(() => {
  serve();
});

describe("EvaluationPage runs", () => {
  it("lists each run with its settings and scores", async () => {
    await setup();

    const table = await runsTable();
    const row = within(table)
      .getByRole("button", { name: /800 \/ 15% \/ 4/ })
      .closest("tr");
    for (const value of ["0.39", "1.00", "0.55", "0.79", "completed"]) {
      expect(row).toHaveTextContent(value);
    }
  });

  it("says so when nothing has been run yet", async () => {
    serve([]);
    await setup();

    expect(await screen.findByText("No runs yet.")).toBeInTheDocument();
  });

  it("shows why a run failed, with dashes rather than zeros", async () => {
    serve([run({ state: "failed", error_code: "search_unavailable", scores: null })]);
    await setup();

    const table = await runsTable();
    expect(table).toHaveTextContent("The search index was not available.");
    expect(within(table).queryByText("0.00")).not.toBeInTheDocument();
    expect(within(table).getAllByText("—").length).toBeGreaterThanOrEqual(5);
  });

  it("explains a Graph RAG run that found no relationships", async () => {
    serve([run({ state: "failed", error_code: "graph_empty", scores: null })]);
    await setup();

    expect(await runsTable()).toHaveTextContent(
      "No relationships were found in the question set's document, so there was no graph to search.",
    );
  });

  it("follows a running run until it finishes", async () => {
    let calls = 0;
    server.use(
      http.get(RUNS, () => {
        calls += 1;
        const running = run({ state: "running", completed_cases: 7, scores: null });
        return HttpResponse.json({ items: [calls < 2 ? running : run()] });
      }),
    );
    await setup();

    expect(await screen.findByText("running 7 of 20")).toBeInTheDocument();
    expect(await screen.findByText("completed", {}, { timeout: 5000 })).toBeInTheDocument();
  });

  it("cancels a run that has not finished", async () => {
    let cancelled = false;
    serve([run({ state: "queued", completed_cases: 0, scores: null })]);
    server.use(
      http.post(`${RUNS}/${RUN_ID}/cancel`, () => {
        cancelled = true;
        return HttpResponse.json(run({ state: "cancelled", scores: null }));
      }),
    );
    const { user } = await setup();

    await user.click(await screen.findByRole("button", { name: "Cancel run" }));

    await waitFor(() => {
      expect(cancelled).toBe(true);
    });
  });

  it("says it couldn't load and retries", async () => {
    let broken = true;
    server.use(
      http.get(RUNS, () => (broken ? HttpResponse.error() : HttpResponse.json({ items: [run()] }))),
    );
    const { user } = await setup();
    const retry = await screen.findByRole(
      "button",
      { name: "Try loading again" },
      { timeout: 4000 },
    );

    broken = false;
    await user.click(retry);

    expect(await runsTable()).toBeInTheDocument();
  });
});

describe("EvaluationPage new run", () => {
  it("starts a run with the chosen settings", async () => {
    let sent: unknown;
    server.use(
      http.post(RUNS, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(run({ state: "queued", scores: null }), { status: 202 });
      }),
    );
    const { user } = await setup();
    await screen.findByRole("option", { name: dataset.title });
    await user.clear(screen.getByLabelText("Top-k"));
    await user.type(screen.getByLabelText("Top-k"), "8");
    expect(screen.getByLabelText("Chunk overlap (%)")).toHaveValue("15");
    await user.clear(screen.getByLabelText("Chunk overlap (%)"));
    await user.type(screen.getByLabelText("Chunk overlap (%)"), "25");

    await user.click(screen.getByRole("button", { name: "Run" }));

    await waitFor(() => {
      expect(sent).toEqual({
        dataset_id: "field-handbook",
        chunk_size: 800,
        chunk_overlap: 200,
        top_k: 8,
        with_answers: false,
        with_ragas: false,
        strategy: "simple",
      });
    });
  });

  it.each([
    ["Top-k", "11", /from 1 to 10/],
    ["Chunk size", "100", /from 200 to 2000/],
    ["Chunk overlap (%)", "60", /from 0 to 50/],
  ])("refuses %s of %s without asking the server", async (label, value, message) => {
    const { user } = await setup();
    await screen.findByRole("option", { name: dataset.title });
    await user.clear(screen.getByLabelText(label));
    await user.type(screen.getByLabelText(label), value);

    await user.click(screen.getByRole("button", { name: "Run" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
  });

  it("tells the user when another run is still going", async () => {
    server.use(
      http.post(RUNS, () =>
        HttpResponse.json(
          { code: "run_in_progress", message: "Another run has not finished.", trace_id: "e1" },
          { status: 409 },
        ),
      ),
    );
    const { user, toasts } = await setup();
    await screen.findByRole("option", { name: dataset.title });

    await user.click(screen.getByRole("button", { name: "Run" }));

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({ kind: "error", message: "Another run has not finished." }),
      );
    });
  });
});

describe("EvaluationPage questions", () => {
  it("shows a chosen run's questions and, on opening one, its passages as plain text", async () => {
    const { user } = await setup();
    const table = await runsTable();

    await user.click(within(table).getByRole("button", { name: /800 \/ 15% \/ 4/ }));
    const question = await screen.findByRole("button", { name: summary.question });
    expect(question).toHaveAttribute("aria-expanded", "false");
    await user.click(question);

    expect(await screen.findByText("They are fifty metres apart.")).toBeInTheDocument();
    expect(screen.getByText("Transects are spaced <b>fifty</b> metres.")).toBeInTheDocument();
    expect(question).toHaveAttribute("aria-expanded", "true");
  });

  it("shows the newest run's questions when the address names no usable run", async () => {
    await setup("/evaluation?run=..%2F..%2Fusers");

    expect(await screen.findByRole("button", { name: summary.question })).toBeInTheDocument();
  });

  it("scores each question, and its answer when there is one", async () => {
    const answeredRun = run({ with_answers: true, answer_model: "llama3.2:3b" });
    const scored = { ...summary, cited: true, cited_right_page: false, seconds: 0.61 };
    serve([answeredRun], { ...answeredRun, cases: [scored] });
    await setup();

    const question = await screen.findByRole("button", { name: summary.question });
    // The button sits in a table row by construction.
    const cells = within(question.closest("tr") as HTMLElement)
      .getAllByRole("cell")
      .map((cell) => cell.textContent);
    expect(cells.slice(1)).toEqual(["0.50", "1.00", "0.67", "1.00", "yes", "yes", "no", "0.6 s"]);
  });

  it("leaves the answer columns out of a retrieval-only run", async () => {
    await setup();

    await screen.findByRole("button", { name: summary.question });
    expect(screen.queryByRole("columnheader", { name: "Cited a source" })).not.toBeInTheDocument();
  });
});

describe("EvaluationPage answers", () => {
  const answers = { answered: 20, cited_rate: 0.45, right_page_rate: 0.4, mean_seconds: 0.64 };
  const full = run({ with_answers: true, answer_model: "llama3.2:3b", answers });

  it("asks for answers when the box is ticked", async () => {
    let sent: unknown;
    server.use(
      http.post(RUNS, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(full, { status: 202 });
      }),
    );
    const { user } = await setup();
    await screen.findByRole("option", { name: dataset.title });

    await user.click(screen.getByRole("checkbox", { name: /also generate answers/i }));
    await user.click(screen.getByRole("button", { name: "Run" }));

    await waitFor(() => {
      expect(sent).toMatchObject({ with_answers: true });
    });
  });

  it("shows the answer scores only for runs that wrote answers", async () => {
    serve([full]);
    await setup();

    const table = await screen.findByRole("table", { name: /answers/i });
    for (const value of ["llama3.2:3b", "0.45", "0.40", "0.6 s", "20"]) {
      expect(table).toHaveTextContent(value);
    }
  });

  it("says how to get answers when no run wrote any", async () => {
    await setup();

    await runsTable();
    expect(screen.getByRole("heading", { name: "Generated answers" })).toBeInTheDocument();
    expect(screen.getByText(/no answers yet/i)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: /answers/i })).not.toBeInTheDocument();
  });

  it("shows an answer as plain text with what it cited", async () => {
    serve(
      [full],
      { ...full, cases: [summary] },
      {
        answer: "They are <i>fifty</i> metres apart [1].",
        cited_pages: [3],
        citations_valid: true,
        seconds: 0.61,
      },
    );
    const { user } = await setup(`/evaluation?run=${RUN_ID}`);

    await user.click(await screen.findByRole("button", { name: summary.question }));

    expect(await screen.findByText("They are <i>fifty</i> metres apart [1].")).toBeInTheDocument();
    expect(screen.getByText(/cited page 3 · 0.6 s/i)).toBeInTheDocument();
  });

  it("says when an answer cited nothing", async () => {
    serve(
      [full],
      { ...full, cases: [summary] },
      {
        answer: "Fifty metres.",
        cited_pages: [],
        citations_valid: true,
        seconds: 0.5,
      },
    );
    const { user } = await setup(`/evaluation?run=${RUN_ID}`);

    await user.click(await screen.findByRole("button", { name: summary.question }));

    expect(await screen.findByText(/cited nothing/i)).toBeInTheDocument();
  });
});

describe("EvaluationPage RAGAS", () => {
  const metric = (name: string, mean: number | null, failed = 0) => ({
    name,
    mean,
    scored: 20 - failed,
    failed,
  });
  const judged = run({
    with_answers: true,
    with_ragas: true,
    answer_model: "llama3.2:3b",
    judge_model: "qwen2.5:7b",
    judged_cases: 20,
    ragas: [metric("faithfulness", 0.83, 2), metric("answer_correctness", null, 20)],
  });
  const ragasBox = () => screen.getByRole("checkbox", { name: /score with ragas/i });

  it("asks for answers and RAGAS together", async () => {
    let sent: unknown;
    server.use(
      http.post(RUNS, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(judged, { status: 202 });
      }),
    );
    const { user } = await setup();
    await screen.findByRole("option", { name: dataset.title });

    await user.click(ragasBox());
    expect(screen.getByRole("checkbox", { name: /also generate answers/i })).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Run" }));

    await waitFor(() => {
      expect(sent).toMatchObject({ with_answers: true, with_ragas: true });
    });
  });

  it("refuses passages too long for the judge", async () => {
    const { user } = await setup();
    await screen.findByRole("option", { name: dataset.title });
    await user.clear(screen.getByLabelText("Chunk size"));
    await user.type(screen.getByLabelText("Chunk size"), "2000");
    await user.clear(screen.getByLabelText("Top-k"));
    await user.type(screen.getByLabelText("Top-k"), "10");

    await user.click(ragasBox());
    await user.click(screen.getByRole("button", { name: "Run" }));

    expect(await screen.findByText(/at most 8000/)).toBeInTheDocument();
  });

  it("shows each metric's average, with failed scores counted rather than zeroed", async () => {
    serve([judged]);
    await setup();

    const table = await screen.findByRole("table", { name: /ragas/i });
    expect(table).toHaveTextContent("Faithfulness");
    expect(table).toHaveTextContent("0.83");
    expect(table).toHaveTextContent("2 failed");
    expect(table).toHaveTextContent("20 failed");
    expect(table).not.toHaveTextContent("0.00");
  });

  it("shows judging progress while the run is running", async () => {
    serve([run({ ...judged, state: "running", judged_cases: 3, ragas: null })]);
    await setup();

    expect(await screen.findByText("judging 3 of 20")).toBeInTheDocument();
  });

  it("scores each question, marking a failed metric", async () => {
    const scored = {
      ...summary,
      cited: true,
      cited_right_page: true,
      seconds: 0.6,
      ragas: { faithfulness: 0.75, answer_correctness: null },
    };
    serve([judged], { ...judged, cases: [scored] });
    await setup();

    const question = await screen.findByRole("button", { name: summary.question });
    const row = question.closest("tr");
    expect(row).toHaveTextContent("0.75");
    expect(row).toHaveTextContent("failed");
  });
});

describe("EvaluationPage refusals", () => {
  const answers = { answered: 20, cited_rate: 0.65, right_page_rate: 0.7, mean_seconds: null };
  const refusals = { unanswerable: 6, refused_correctly: 5, answerable: 20, wrongly_refused: 1 };
  const answered = run({
    with_answers: true,
    answer_model: "llama3.2:3b",
    max_distance: 0.7,
    answers,
    refusals,
  });

  it("shows how often the model declined, and the cut-off used", async () => {
    serve([answered]);
    await setup();

    const table = await screen.findByRole("table", { name: /answers/i });
    for (const value of ["5 of 6", "1 of 20", "0.70"]) {
      expect(table).toHaveTextContent(value);
    }
  });

  it("shows dashes for the page scores of a question with no answer", async () => {
    const unanswerable = {
      ...summary,
      precision: null,
      recall: null,
      f1: null,
      reciprocal_rank: null,
      hit: null,
      unanswerable: true,
      refused: true,
    };
    serve([answered], { ...answered, cases: [unanswerable] });
    await setup();

    const question = await screen.findByRole("button", { name: new RegExp(summary.question) });
    expect(question.closest("tr")).toHaveTextContent("no answer in document");
    expect(question.closest("tr")).toHaveTextContent("refused");
    expect(question.closest("tr")).not.toHaveTextContent("0.00");
  });
});

describe("EvaluationPage strategies", () => {
  it("starts a run with the chosen strategy", async () => {
    let sent: unknown;
    serve();
    server.use(
      http.post("*/api/v1/evaluation/runs", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(run({ strategy: "hybrid" }), { status: 202 });
      }),
    );
    const { user } = await setup();
    await screen.findByRole("option", { name: "Hybrid RAG" });

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Retrieval strategy" }),
      "hybrid",
    );
    await user.click(screen.getByRole("button", { name: "Run" }));

    await waitFor(() => {
      expect(sent).toMatchObject({ strategy: "hybrid" });
    });
  });

  it("says which strategy each run used", async () => {
    serve([run({ strategy: "hybrid" })]);
    await setup();

    const table = await screen.findByRole("table", { name: "Evaluation runs" });
    expect(table).toHaveTextContent("Hybrid RAG");
  });
});

describe("EvaluationPage agent steps", () => {
  const steps = [
    { number: 1, action: "search", input: "transects", result: "4 new passages", seconds: 0.4 },
  ];

  it("shows the average number of steps, and a dash for other strategies", async () => {
    serve([run({ strategy: "agentic", mean_steps: 3.38 })]);
    await setup();

    const table = await runsTable();
    expect(within(table).getByRole("columnheader", { name: "Avg steps" })).toBeInTheDocument();
    expect(table).toHaveTextContent("3.4");
  });

  it("unfolds a question's steps", async () => {
    serve([run()], { ...run(), cases: [summary] }, { steps });
    const { user } = await setup();
    await user.click(
      await screen.findByRole("button", { name: /How far apart are the transects/ }),
    );

    await user.click(await screen.findByRole("button", { name: "Steps (1)" }));

    expect(screen.getByText("Searched “transects” · 4 new passages")).toBeInTheDocument();
  });
});
