import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactElement } from "react";
import { Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ChatList } from "../components/ChatList";
import { ChatPage } from "../components/ChatPage";
import { SidebarChats } from "../components/SidebarChats";
import type { Chat } from "../schemas";

const PROJECT_ID = "c2a7e4b1-93d5-4f68-8a1c-5e0b7d2f9a34";
const LIST = `*/api/v1/projects/${PROJECT_ID}/chat-sessions`;

const rainfall: Chat = {
  id: "e5c9a3d6-0f7a-4e2b-9a59-2c6b4d1f8ea5",
  project_id: PROJECT_ID,
  title: "Rainfall trends",
  strategy: "simple",
  created_at: "2026-12-20T09:00:00Z",
  updated_at: "2026-12-20T09:00:00Z",
};
const erosion: Chat = {
  ...rainfall,
  id: "f6d0b4e7-1a8b-4f3c-8b6a-3d7c5e2a9fb6",
  title: "Erosion at Dumas",
};
const CHAT = `*/api/v1/chat-sessions/${rainfall.id}`;

function serve(...pages: Chat[][]) {
  let call = 0;
  server.use(
    http.get(LIST, () => {
      const items = pages[Math.min(call, pages.length - 1)] ?? [];
      call += 1;
      return HttpResponse.json({ items, next_cursor: null });
    }),
  );
}

async function setup(ui: ReactElement, path = `/projects/${PROJECT_ID}`) {
  const manager = await createSignedInSession({ role: "user" });
  const view = renderWithProviders(
    <Routes>
      <Route path="/projects/:projectId" element={ui} />
      <Route path="/projects/:projectId/chats/:chatId" element={<p>Chat page</p>} />
    </Routes>,
    { manager, path },
  );
  return { ...view, user: userEvent.setup() };
}

async function choose(user: ReturnType<typeof userEvent.setup>, item: string) {
  await user.click(await screen.findByRole("button", { name: `Options for ${rainfall.title}` }));
  await user.click(await screen.findByRole("menuitem", { name: item }));
}

describe("ChatList", () => {
  const list = <ChatList projectId={PROJECT_ID} />;

  it("says there are no chats and offers one", async () => {
    serve([]);
    await setup(list);

    expect(await screen.findByText("No chats in this project yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New chat" })).toBeInTheDocument();
  });

  it("links to each chat", async () => {
    serve([rainfall, erosion]);
    await setup(list);

    expect(await screen.findByRole("link", { name: /Rainfall trends/ })).toHaveAttribute(
      "href",
      `/projects/${PROJECT_ID}/chats/${rainfall.id}`,
    );
    expect(screen.getByRole("link", { name: /Erosion at Dumas/ })).toBeInTheDocument();
  });

  it("creates a chat and opens it", async () => {
    serve([]);
    let creates = 0;
    server.use(
      http.post(LIST, () => {
        creates += 1;
        return HttpResponse.json(rainfall, { status: 201 });
      }),
    );
    const { user } = await setup(list);

    await user.click(await screen.findByRole("button", { name: "New chat" }));

    expect(await screen.findByText("Chat page")).toBeInTheDocument();
    expect(creates).toBe(1);
  });

  it("says loading failed, not that there are no chats, and retries", async () => {
    server.use(http.get(LIST, () => new HttpResponse(null, { status: 500 })));
    const { user } = await setup(list);
    await screen.findByText("Couldn't load the chats.");
    expect(screen.queryByText("No chats in this project yet")).not.toBeInTheDocument();
    serve([rainfall]);

    await user.click(screen.getByRole("button", { name: "Try loading again" }));

    expect(await screen.findByText(rainfall.title)).toBeInTheDocument();
  });

  it("renames a chat", async () => {
    serve([rainfall], [{ ...rainfall, title: "Monsoon onset" }]);
    const bodies: unknown[] = [];
    server.use(
      http.patch(CHAT, async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ ...rainfall, title: "Monsoon onset" });
      }),
    );
    const { user } = await setup(list);
    await choose(user, "Rename");
    const dialog = within(screen.getByRole("dialog", { name: "Rename chat" }));

    await user.clear(dialog.getByLabelText("Title"));
    await user.type(dialog.getByLabelText("Title"), "  Monsoon onset ");
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Monsoon onset")).toBeInTheDocument();
    expect(bodies).toEqual([{ title: "Monsoon onset" }]);
  });

  it("refuses a blank title without sending it", async () => {
    serve([rainfall]);
    const { user } = await setup(list);
    await choose(user, "Rename");
    const dialog = within(screen.getByRole("dialog", { name: "Rename chat" }));

    await user.clear(dialog.getByLabelText("Title"));
    await user.click(dialog.getByRole("button", { name: "Save" }));

    expect(dialog.getByText("Enter a title.")).toBeInTheDocument();
  });

  it("deletes a chat only after confirming", async () => {
    serve([rainfall], []);
    let deletes = 0;
    server.use(
      http.delete(CHAT, () => {
        deletes += 1;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await setup(list);
    await choose(user, "Delete");
    const dialog = within(screen.getByRole("dialog", { name: "Delete chat" }));
    expect(deletes).toBe(0);

    await user.click(dialog.getByRole("button", { name: "Delete chat" }));

    expect(await screen.findByText("No chats in this project yet")).toBeInTheDocument();
    expect(deletes).toBe(1);
  });

  it("loads more when asked", async () => {
    server.use(
      http.get(LIST, ({ request }) =>
        new URL(request.url).searchParams.has("cursor")
          ? HttpResponse.json({ items: [erosion], next_cursor: null })
          : HttpResponse.json({ items: [rainfall], next_cursor: "next" }),
      ),
    );
    const { user } = await setup(list);

    await user.click(await screen.findByRole("button", { name: "Show more" }));

    expect(await screen.findByText(erosion.title)).toBeInTheDocument();
  });
});

describe("SidebarChats", () => {
  it("lists the project's chats as links", async () => {
    serve([rainfall]);
    await setup(<SidebarChats projectId={PROJECT_ID} />);

    expect(await screen.findByRole("link", { name: rainfall.title })).toHaveAttribute(
      "href",
      `/projects/${PROJECT_ID}/chats/${rainfall.id}`,
    );
  });
});

describe("ChatPage", () => {
  async function open(chatId = rainfall.id) {
    server.use(
      http.get(`${CHAT}/messages`, () => HttpResponse.json({ items: [], next_cursor: null })),
    );
    const manager = await createSignedInSession({ role: "user" });
    const { toasts } = renderWithProviders(
      <Routes>
        <Route path="/projects/:projectId" element={<p>Project page</p>} />
        <Route
          path="/projects/:projectId/chats/:chatId"
          element={<ChatPage projectName="Monsoon Study" />}
        />
      </Routes>,
      { manager, path: `/projects/${PROJECT_ID}/chats/${chatId}` },
    );
    return { user: userEvent.setup(), toasts };
  }

  it("changes the chat's strategy from the header", async () => {
    let sent: unknown;
    server.use(
      http.get(CHAT, () => HttpResponse.json(rainfall)),
      http.patch(CHAT, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...rainfall, strategy: "hybrid" });
      }),
    );
    const { user } = await open();
    const select = await screen.findByRole("combobox", { name: "Retrieval strategy" });
    await screen.findByRole("option", { name: "Hybrid RAG" });

    await user.selectOptions(select, "hybrid");

    await waitFor(() => {
      expect(select).toHaveValue("hybrid");
    });
    expect(sent).toEqual({ strategy: "hybrid" });
  });

  it("keeps the old strategy when the change fails", async () => {
    server.use(
      http.get(CHAT, () => HttpResponse.json(rainfall)),
      http.patch(CHAT, () => new HttpResponse(null, { status: 500 })),
    );
    const { user, toasts } = await open();
    const select = await screen.findByRole("combobox", { name: "Retrieval strategy" });
    await screen.findByRole("option", { name: "Hybrid RAG" });

    await user.selectOptions(select, "hybrid");

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(select).toHaveValue("simple");
  });

  it("shows the chat under its project", async () => {
    server.use(http.get(CHAT, () => HttpResponse.json(rainfall)));
    await open();

    expect(await screen.findByRole("heading", { name: rainfall.title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Monsoon Study" })).toHaveAttribute(
      "href",
      `/projects/${PROJECT_ID}`,
    );
  });

  it.each([
    ["is missing", () => new HttpResponse(null, { status: 404 })],
    [
      "belongs to another project",
      () => HttpResponse.json({ ...rainfall, project_id: erosion.id }),
    ],
  ])("says the chat doesn't exist when it %s", async (_case, respond) => {
    server.use(http.get(CHAT, respond));
    await open();

    expect(await screen.findByText("This chat doesn't exist.")).toBeInTheDocument();
  });

  it("never sends a request for an address that is not a chat ID", async () => {
    await open("..%2Fusers");

    expect(screen.getByText("This chat doesn't exist.")).toBeInTheDocument();
  });

  it.each(["Rename", "Delete"])("returns focus to the menu after closing %s", async (item) => {
    server.use(http.get(CHAT, () => HttpResponse.json(rainfall)));
    const { user } = await open();

    await choose(user, item);
    await user.click(await screen.findByRole("button", { name: "Close" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: `Options for ${rainfall.title}` })).toHaveFocus();
    });
  });

  it("goes back to the project after deleting the open chat", async () => {
    server.use(
      http.get(CHAT, () => HttpResponse.json(rainfall)),
      http.delete(CHAT, () => new HttpResponse(null, { status: 204 })),
    );
    const { user } = await open();
    await choose(user, "Delete");

    await user.click(screen.getByRole("button", { name: "Delete chat" }));

    await waitFor(() => {
      expect(screen.getByText("Project page")).toBeInTheDocument();
    });
  });
});
