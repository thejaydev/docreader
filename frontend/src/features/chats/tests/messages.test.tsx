import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ChatPage } from "../components/ChatPage";
import type { Message, Source } from "../schemas";

const PROJECT_ID = "c2a7e4b1-93d5-4f68-8a1c-5e0b7d2f9a34";
const CHAT_ID = "e5c9a3d6-0f7a-4e2b-9a59-2c6b4d1f8ea5";
const CHAT = `*/api/v1/chat-sessions/${CHAT_ID}`;
const MESSAGES = `${CHAT}/messages`;
const QUESTION = "How much shoreline did Dumas beach lose?";

const source: Source = {
  number: 1,
  document_id: "a1f4c2e8-6b3d-4a9e-8c17-52d0b9f6e341",
  document_name: "coast-survey.pdf",
  page: 2,
  excerpt: "Coastal erosion near Dumas beach removed forty metres of shoreline.",
};
const question: Message = {
  id: "0b7d2f9a-34c2-4a7e-9b11-93d54f688a1c",
  role: "user",
  content: QUESTION,
  status: "complete",
  error_code: null,
  strategy: null,
  sources: [],
  steps: [],
  created_at: "2026-12-20T09:00:00Z",
};
function answerWith(content: string, changes: Partial<Message> = {}): Message {
  return {
    ...question,
    id: "7e2b9a59-2c6b-4d1f-8ea5-e5c9a3d60f7a",
    role: "assistant",
    content,
    sources: [source],
    ...changes,
  };
}

const sse = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

/** Serves the events as an event stream; `open` leaves the answer unfinished. */
function stream(events: string[], { open = false } = {}) {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      // Split mid-event, as a network would.
      const bytes = encoder.encode(events.join(""));
      controller.enqueue(bytes.slice(0, 7));
      controller.enqueue(bytes.slice(7));
      if (!open) controller.close();
    },
  });
  return new HttpResponse(body, { headers: { "Content-Type": "text/event-stream" } });
}

function finished(content: string, changes: Partial<Message> = {}) {
  const saved = answerWith(content, changes);
  return stream([
    sse("question", question),
    sse("sources", { sources: saved.sources }),
    sse("token", { text: content }),
    sse("done", saved),
  ]);
}

function serveHistory(items: Message[], nextCursor: string | null = null) {
  server.use(
    http.get(CHAT, () =>
      HttpResponse.json({
        id: CHAT_ID,
        project_id: PROJECT_ID,
        title: "Coast",
        strategy: "simple",
        created_at: "2026-12-20T09:00:00Z",
        updated_at: "2026-12-20T09:00:00Z",
      }),
    ),
    http.get(MESSAGES, ({ request }) =>
      new URL(request.url).searchParams.has("cursor")
        ? HttpResponse.json({
            items: [{ ...question, id: "3d7c5e2a-9fb6-4f3c-8b6a-1a8bf6d0b4e7", content: "Older" }],
            next_cursor: null,
          })
        : HttpResponse.json({ items, next_cursor: nextCursor }),
    ),
  );
}

async function setup() {
  const manager = await createSignedInSession({ role: "user" });
  const view = renderWithProviders(
    <Routes>
      <Route
        path="/projects/:projectId/chats/:chatId"
        element={<ChatPage projectName="Coast survey" />}
      />
    </Routes>,
    { manager, path: `/projects/${PROJECT_ID}/chats/${CHAT_ID}` },
  );
  return { ...view, user: userEvent.setup() };
}

const box = () => screen.findByRole("textbox", { name: "Your question" });

async function send(user: ReturnType<typeof userEvent.setup>, text = QUESTION) {
  const input = await box();
  await waitFor(() => {
    expect(input).toBeEnabled();
  });
  await user.type(input, `${text}{Enter}`);
}

describe("Conversation", () => {
  it("invites a first question in an empty chat", async () => {
    serveHistory([]);
    await setup();

    expect(await screen.findByText("Ask a question about your sources")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("shows the saved messages oldest first and loads older ones", async () => {
    serveHistory([answerWith("Forty metres [1]."), question], "older");
    const { user } = await setup();

    await user.click(await screen.findByRole("button", { name: "Load older messages" }));

    expect(await screen.findByText("Older")).toBeInTheDocument();
    const text = document.body.textContent;
    expect(text.indexOf("Older")).toBeLessThan(text.indexOf(QUESTION));
    expect(text.indexOf(QUESTION)).toBeLessThan(text.indexOf("Forty metres"));
  });

  it("scrolls to the very end of the page, clear of the message box", async () => {
    const scrollTo = vi.spyOn(window, "scrollTo");
    vi.spyOn(document.documentElement, "scrollHeight", "get").mockReturnValue(2400);
    serveHistory([answerWith("Forty metres [1]."), question]);

    await setup();
    await screen.findByText(QUESTION);

    expect(scrollTo).toHaveBeenLastCalledWith(0, 2400);
    vi.restoreAllMocks();
  });

  it("sends a question and shows the streamed answer", async () => {
    serveHistory([]);
    let sent: unknown;
    server.use(
      http.post(MESSAGES, async ({ request }) => {
        sent = await request.json();
        return finished("Dumas beach lost forty metres [1].");
      }),
    );
    const { user } = await setup();

    await send(user);

    expect(await screen.findByText(/Dumas beach lost forty metres/)).toBeInTheDocument();
    expect(screen.getByText(QUESTION)).toBeInTheDocument();
    expect(sent).toEqual({ content: QUESTION });
    expect(await box()).toHaveValue("");
  });

  it("adds a new line on Shift+Enter without sending", async () => {
    serveHistory([]);
    const { user } = await setup();
    const input = await box();
    await waitFor(() => {
      expect(input).toBeEnabled();
    });

    await user.type(input, "one{Shift>}{Enter}{/Shift}two");

    expect(input).toHaveValue("one\ntwo");
  });

  it("can stop an answer and keeps what arrived", async () => {
    serveHistory([]);
    server.use(
      http.post(MESSAGES, () =>
        stream(
          [
            sse("question", question),
            sse("sources", { sources: [source] }),
            sse("token", { text: "Dumas beach lost" }),
          ],
          { open: true },
        ),
      ),
    );
    const { user } = await setup();
    await send(user);
    await screen.findByText("Dumas beach lost");

    await user.click(screen.getByRole("button", { name: "Stop" }));

    expect(await screen.findByText("Stopped")).toBeInTheDocument();
    expect(screen.getByText("Dumas beach lost")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeInTheDocument();
  });

  it("says why an answer failed and retries the question", async () => {
    serveHistory([]);
    const asked: unknown[] = [];
    server.use(
      http.post(MESSAGES, async ({ request }) => {
        asked.push(await request.json());
        const failed = answerWith("", { status: "failed", error_code: "model_unavailable" });
        return asked.length === 1
          ? stream([
              sse("question", question),
              sse("error", { code: "model_unavailable", message: "Down.", answer: failed }),
            ])
          : finished("Forty metres [1].", { id: "9a592c6b-4d1f-4ea5-95c9-a3d60f7a7e2b" });
      }),
    );
    const { user } = await setup();
    await send(user);

    expect(await screen.findByText(/Ollama is running/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText(/Forty metres/)).toBeInTheDocument();
    expect(asked).toEqual([{ content: QUESTION }, { content: QUESTION }]);
  });

  it("tells the user to build the graph when Graph RAG has none", async () => {
    serveHistory([]);
    server.use(
      http.post(MESSAGES, () =>
        stream([
          sse("question", question),
          sse("error", {
            code: "graph_not_ready",
            message: "No graph.",
            answer: answerWith("", { status: "failed", error_code: "graph_not_ready" }),
          }),
        ]),
      ),
    );
    const { user } = await setup();
    await send(user);

    expect(await screen.findByText(/no knowledge graph yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Sources" })).toHaveAttribute(
      "href",
      expect.stringContaining("tab=sources"),
    );
  });

  it("keeps the question when the server refuses it", async () => {
    serveHistory([]);
    server.use(
      http.post(MESSAGES, () =>
        HttpResponse.json(
          { code: "answer_in_progress", message: "Still answering.", trace_id: "t-409" },
          { status: 409 },
        ),
      ),
    );
    const { user, toasts } = await setup();

    await send(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ message: "Still answering." }));
    });
    expect(await box()).toHaveValue(QUESTION);
  });

  it("tells the user when the connection drops mid-answer", async () => {
    serveHistory([]);
    server.use(
      http.post(MESSAGES, () =>
        stream([sse("question", question), sse("token", { text: "Dumas" })]),
      ),
    );
    const { user, toasts } = await setup();

    await send(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
  });

  it("points to the sources when there was nothing to search", async () => {
    serveHistory([
      answerWith("There is nothing to search yet.", { status: "no_sources", sources: [] }),
      question,
    ]);
    await setup();

    expect(await screen.findByRole("link", { name: "Add sources" })).toHaveAttribute(
      "href",
      `/projects/${PROJECT_ID}?tab=sources`,
    );
  });

  it("offers a retry when the messages can't be loaded", async () => {
    serveHistory([]);
    server.use(http.get(MESSAGES, () => HttpResponse.error()));
    await setup();

    expect(await screen.findByText("Couldn't load the messages.")).toBeInTheDocument();
  });
});

describe("One question at a time", () => {
  it("locks the box until the answer is finished", async () => {
    serveHistory([]);
    let posts = 0;
    server.use(
      http.post(MESSAGES, () => {
        posts += 1;
        return stream([sse("question", question)], { open: true });
      }),
    );
    const { user } = await setup();
    await send(user);
    await screen.findByRole("button", { name: "Stop" });

    await user.type(await box(), "Another one{Enter}");

    expect(await box()).toHaveAttribute("readonly");
    expect(await box()).toHaveValue("");
    expect(screen.queryByRole("button", { name: "Send" })).not.toBeInTheDocument();
    expect(posts).toBe(1);
  });

  it("counts down before the next question when the limit is reached", async () => {
    serveHistory([]);
    server.use(
      http.post(MESSAGES, () =>
        HttpResponse.json(
          { code: "rate_limited", message: "Too many requests.", trace_id: "t-429" },
          { status: 429, headers: { "Retry-After": "42" } },
        ),
      ),
    );
    const { user } = await setup();

    await send(user);

    expect(await screen.findByRole("button", { name: /Wait 0:4/ })).toBeDisabled();
    expect(await box()).toHaveValue(QUESTION);
  });
});

describe("Citations", () => {
  it("shows the source in a tooltip on the number", async () => {
    serveHistory([answerWith("Forty metres were lost [1]."), question]);
    const { user } = await setup();
    const marker = await screen.findByRole("button", { name: "Source 1" });

    await user.hover(marker);

    const tooltip = await screen.findByRole("tooltip");
    expect(within(tooltip).getByText("coast-survey.pdf · page 2")).toBeInTheDocument();
    expect(within(tooltip).getByText(/forty metres of shoreline/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "1" })).not.toBeInTheDocument();
  });

  it("opens from the keyboard and closes on Escape", async () => {
    serveHistory([answerWith("Forty metres [1]."), question]);
    const { user } = await setup();
    const marker = await screen.findByRole("button", { name: "Source 1" });

    marker.focus();
    expect(await screen.findByRole("tooltip")).toBeInTheDocument();
    await user.keyboard("{Escape}");

    await waitFor(() => {
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    });
  });

  it("leaves a number with no source as plain text", async () => {
    serveHistory([answerWith("Lost [1] and also [7]."), question]);
    await setup();

    await screen.findByRole("button", { name: "Source 1" });

    expect(screen.queryByRole("button", { name: "Source 7" })).not.toBeInTheDocument();
    expect(screen.getByText(/\[7\]/)).toBeInTheDocument();
  });

  it("lists the numbers at the end when the answer cites nothing", async () => {
    serveHistory([answerWith("Forty metres."), question]);
    await setup();

    expect(await screen.findByRole("button", { name: "Source 1" })).toBeInTheDocument();
  });
});

describe("Untrusted answers", () => {
  it("renders tables and bold but no HTML, images or outside links", async () => {
    const hostile = [
      "**Loss** <img src=x onerror=alert(1)> <script>alert(1)</script>",
      "![tracker](https://example.org/pixel.png) [click](https://example.org/steal)",
      "",
      "| Beach | Metres |",
      "| --- | --- |",
      "| Dumas | 40 |",
    ].join("\n");
    serveHistory([answerWith(hostile), question]);
    await setup();

    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(screen.getByText("Loss").tagName).toBe("STRONG");
    expect(document.querySelector("img, script")).toBeNull();
    expect(screen.queryByRole("link", { name: "click" })).not.toBeInTheDocument();
  });
});

describe("Agent steps", () => {
  const searched = {
    number: 1,
    action: "search",
    input: "transect spacing",
    result: "4 new passages",
    seconds: 0.4,
  };
  const checked = { number: 2, action: "check", input: "", result: "supported", seconds: 1.1 };

  it("shows each step while the answer is still being worked out", async () => {
    serveHistory([]);
    server.use(
      http.post(MESSAGES, () =>
        stream([sse("question", question), sse("step", searched)], { open: true }),
      ),
    );
    const { user } = await setup();

    await send(user);

    expect(await screen.findByRole("list", { name: "Steps so far" })).toHaveTextContent(
      "Searched “transect spacing” · 4 new passages",
    );
    expect(screen.getByRole("status")).toHaveTextContent("Searched “transect spacing”");
  });

  it("folds a finished answer's steps away until asked", async () => {
    serveHistory([answerWith("Forty metres [1].", { steps: [searched, checked] }), question]);
    const { user } = await setup();
    const fold = await screen.findByRole("button", {
      name: "How Veda found this · 2 steps · 2 s",
    });
    expect(fold).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText(/Checked draft/)).not.toBeInTheDocument();

    await user.click(fold);

    expect(fold).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Checked draft · supported by the sources")).toBeInTheDocument();
  });

  it("offers nothing to unfold on an answer without steps", async () => {
    serveHistory([answerWith("Forty metres [1]."), question]);
    await setup();
    await screen.findByText(QUESTION);

    expect(screen.queryByRole("button", { name: /How Veda found this/ })).not.toBeInTheDocument();
  });
});
