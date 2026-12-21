import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { makeUser } from "@/test/fixtures";
import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { UsersPage } from "../components/UsersPage";

const USERS = "*/api/v1/users";
const FAR_FUTURE = "2099-01-01T00:00:00Z";

function accountOf(overrides: Parameters<typeof makeUser>[0] = {}) {
  return {
    ...makeUser(overrides),
    failed_login_count: 0,
    locked_until: null,
    password_changed_at: "2026-12-10T08:00:00Z",
  };
}

const me = accountOf();
const kavita = accountOf({
  id: "a1f2c3d4-0001-4aaa-8bbb-111122223333",
  email: "kavita.joshi@vnsgu.ac.in",
  role: "user",
});
const arjun = accountOf({
  id: "a1f2c3d4-0002-4aaa-8bbb-111122223333",
  email: "arjun.patel@vnsgu.ac.in",
  role: "user",
  is_active: false,
});
const nisha = {
  ...accountOf({
    id: "a1f2c3d4-0003-4aaa-8bbb-111122223333",
    email: "nisha.shah@vnsgu.ac.in",
    role: "user",
    must_change_password: true,
  }),
  locked_until: FAR_FUTURE,
};
const everyone = [me, kavita, arjun, nisha];

function page(items = everyone, total = items.length, offset = 0) {
  return { items, total, limit: 20, offset };
}

function listReturns(body: object) {
  server.use(http.get(USERS, () => HttpResponse.json(body)));
}

async function setup() {
  const manager = await createSignedInSession();
  const view = renderWithProviders(<UsersPage />, { manager });
  return { ...view, user: userEvent.setup() };
}

function rowOf(email: string) {
  return screen.getByRole("row", { name: new RegExp(email.replace(".", "\\.")) });
}

describe("UsersPage listing", () => {
  it("shows every account with its role and status", async () => {
    listReturns(page());
    await setup();

    expect(await screen.findByText("kavita.joshi@vnsgu.ac.in")).toBeInTheDocument();
    expect(within(rowOf("arjun.patel@vnsgu.ac.in")).getByText("Disabled")).toBeInTheDocument();
    expect(within(rowOf("nisha.shah@vnsgu.ac.in")).getByText("Locked")).toBeInTheDocument();
    expect(
      within(rowOf("nisha.shah@vnsgu.ac.in")).getByText("Must change password"),
    ).toBeInTheDocument();
    expect(within(rowOf("kavita.joshi@vnsgu.ac.in")).getByText("Active")).toBeInTheDocument();
  });

  it("marks the signed-in admin as You and offers no actions on that row", async () => {
    listReturns(page());
    await setup();

    const own = await screen.findByRole("row", { name: /meera\.iyer/ });
    expect(within(own).getByText("You")).toBeInTheDocument();
    expect(within(own).queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows a loading table first", async () => {
    listReturns(page());
    await setup();

    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");
    await screen.findByText("kavita.joshi@vnsgu.ac.in");
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "false");
  });

  it("tells the user with a toast when the list cannot be loaded and retries", async () => {
    listReturns(page());
    server.use(http.get(USERS, () => HttpResponse.error(), { once: true }));
    const { user, toasts } = await setup();

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    await user.click(await screen.findByRole("button", { name: "Try loading again" }));

    expect(await screen.findByText("kavita.joshi@vnsgu.ac.in")).toBeInTheDocument();
  });

  it("asks for the next page of twenty when the next button is used", async () => {
    const offsets: string[] = [];
    server.use(
      http.get(USERS, ({ request }) => {
        const offset = new URL(request.url).searchParams.get("offset") ?? "";
        offsets.push(offset);
        return HttpResponse.json(page(everyone, 45, Number(offset)));
      }),
    );
    const { user } = await setup();
    await screen.findByText("kavita.joshi@vnsgu.ac.in");
    expect(screen.getByText(/1–4 of 45/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Next page" }));

    await waitFor(() => {
      expect(offsets).toContain("20");
    });
    expect(screen.getByRole("button", { name: "Previous page" })).toBeEnabled();
  });

  it("disables both page buttons when everything fits on one page", async () => {
    listReturns(page());
    await setup();
    await screen.findByText("kavita.joshi@vnsgu.ac.in");

    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
  });
});

describe("UsersPage actions", () => {
  it("creates a user and refreshes the list", async () => {
    let received: unknown;
    let listed = 0;
    server.use(
      http.get(USERS, () => {
        listed += 1;
        return HttpResponse.json(page());
      }),
      http.post(USERS, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(
          accountOf({ email: "dev.trivedi@vnsgu.ac.in", must_change_password: true }),
          {
            status: 201,
          },
        );
      }),
    );
    const { user, toasts } = await setup();
    await screen.findByText("kavita.joshi@vnsgu.ac.in");

    await user.click(screen.getByRole("button", { name: /new user/i }));
    const dialog = await screen.findByRole("dialog", { name: "New user" });
    await user.type(within(dialog).getByLabelText("Email"), "dev.trivedi@vnsgu.ac.in");
    await user.type(
      within(dialog).getByLabelText("Temporary password"),
      "Lantern-Ridge-Harbour-58!",
    );
    await user.click(within(dialog).getByRole("button", { name: "Create user" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    expect(received).toEqual({
      email: "dev.trivedi@vnsgu.ac.in",
      password: "Lantern-Ridge-Harbour-58!",
      role: "user",
      must_change_password: true,
    });
    expect(listed).toBeGreaterThanOrEqual(2);
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "success",
        message: "Account created for dev.trivedi@vnsgu.ac.in.",
      }),
    );
  });

  it("checks the new user's fields before sending anything", async () => {
    listReturns(page());
    const { user } = await setup();
    await screen.findByText("kavita.joshi@vnsgu.ac.in");
    await user.click(screen.getByRole("button", { name: /new user/i }));
    const dialog = await screen.findByRole("dialog", { name: "New user" });

    await user.type(within(dialog).getByLabelText("Email"), "not-an-email");
    await user.type(within(dialog).getByLabelText("Temporary password"), "short");
    await user.click(within(dialog).getByRole("button", { name: "Create user" }));

    expect(within(dialog).getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(within(dialog).getByText("Use at least 12 characters.")).toBeInTheDocument();
  });

  it("shows an email that is already registered under the email field", async () => {
    listReturns(page());
    server.use(
      http.post(USERS, () =>
        HttpResponse.json(
          { code: "email_taken", message: "Email in use.", trace_id: "e9" },
          { status: 409 },
        ),
      ),
    );
    const { user, toasts } = await setup();
    await screen.findByText("kavita.joshi@vnsgu.ac.in");
    await user.click(screen.getByRole("button", { name: /new user/i }));
    const dialog = await screen.findByRole("dialog", { name: "New user" });
    await user.type(within(dialog).getByLabelText("Email"), "kavita.joshi@vnsgu.ac.in");
    await user.type(
      within(dialog).getByLabelText("Temporary password"),
      "Lantern-Ridge-Harbour-58!",
    );

    await user.click(within(dialog).getByRole("button", { name: "Create user" }));

    expect(
      await within(dialog).findByText("This email is already registered."),
    ).toBeInTheDocument();
    expect(toasts.shown.filter((toast) => toast.kind === "error")).toEqual([]);
  });

  it("changes only the role that was edited", async () => {
    let received: unknown;
    listReturns(page());
    server.use(
      http.patch(`${USERS}/${kavita.id}`, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json({ ...kavita, role: "admin" });
      }),
    );
    const { user } = await setup();
    await user.click(await screen.findByRole("button", { name: "Edit kavita.joshi@vnsgu.ac.in" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit user" });
    expect(within(dialog).getByRole("button", { name: "Save changes" })).toBeDisabled();

    await user.selectOptions(within(dialog).getByLabelText("Role"), "admin");
    await user.click(within(dialog).getByRole("button", { name: "Save changes" }));

    await waitFor(() => {
      expect(received).toEqual({ role: "admin" });
    });
  });

  it("deactivates only after the user confirms", async () => {
    let received: unknown;
    listReturns(page());
    server.use(
      http.patch(`${USERS}/${kavita.id}`, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json({ ...kavita, is_active: false });
      }),
    );
    const { user, toasts } = await setup();
    await user.click(
      await screen.findByRole("button", { name: "Deactivate kavita.joshi@vnsgu.ac.in" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Deactivate user" });
    expect(received).toBeUndefined();

    await user.click(within(dialog).getByRole("button", { name: "Deactivate" }));

    await waitFor(() => {
      expect(received).toEqual({ is_active: false });
    });
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "success",
        message: "kavita.joshi@vnsgu.ac.in was deactivated.",
      }),
    );
  });

  it("does nothing when the deactivation is cancelled", async () => {
    listReturns(page());
    const { user } = await setup();
    await user.click(
      await screen.findByRole("button", { name: "Deactivate kavita.joshi@vnsgu.ac.in" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Deactivate user" });

    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  it("activates a disabled account straight away", async () => {
    let received: unknown;
    listReturns(page());
    server.use(
      http.patch(`${USERS}/${arjun.id}`, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json({ ...arjun, is_active: true });
      }),
    );
    const { user } = await setup();

    await user.click(
      await screen.findByRole("button", { name: "Activate arjun.patel@vnsgu.ac.in" }),
    );

    await waitFor(() => {
      expect(received).toEqual({ is_active: true });
    });
  });

  it("unlocks a locked account", async () => {
    let called = false;
    listReturns(page());
    server.use(
      http.post(`${USERS}/${nisha.id}/unlock`, () => {
        called = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, toasts } = await setup();

    await user.click(await screen.findByRole("button", { name: "Unlock nisha.shah@vnsgu.ac.in" }));

    await waitFor(() => {
      expect(called).toBe(true);
    });
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "success" }));
    expect(
      screen.queryByRole("button", { name: "Unlock kavita.joshi@vnsgu.ac.in" }),
    ).not.toBeInTheDocument();
  });

  it("resets a password and asks for a change at the next sign-in by default", async () => {
    let received: unknown;
    listReturns(page());
    server.use(
      http.post(`${USERS}/${kavita.id}/reset-password`, async ({ request }) => {
        received = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = await setup();
    await user.click(
      await screen.findByRole("button", { name: "Reset password for kavita.joshi@vnsgu.ac.in" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Reset password" });

    await user.type(within(dialog).getByLabelText("New password"), "Harbour-Lantern-Ridge-58!");
    await user.click(within(dialog).getByRole("button", { name: "Reset password" }));

    await waitFor(() => {
      expect(received).toEqual({
        new_password: "Harbour-Lantern-Ridge-58!",
        must_change_password: true,
      });
    });
  });

  it("shows the server's reason as a toast when the last administrator cannot be changed", async () => {
    listReturns(page());
    server.use(
      http.patch(`${USERS}/${kavita.id}`, () =>
        HttpResponse.json(
          {
            code: "last_admin",
            message: "At least one administrator must stay active.",
            trace_id: "l1",
          },
          { status: 409 },
        ),
      ),
    );
    const { user, toasts } = await setup();
    await user.click(
      await screen.findByRole("button", { name: "Deactivate kavita.joshi@vnsgu.ac.in" }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Deactivate user" });

    await user.click(within(dialog).getByRole("button", { name: "Deactivate" }));

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({
          kind: "error",
          message: "At least one administrator must stay active.",
        }),
      );
    });
  });
});
