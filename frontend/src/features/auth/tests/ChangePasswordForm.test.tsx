import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { makeTokenResponse } from "@/test/fixtures";
import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ChangePasswordForm } from "../components/ChangePasswordForm";

const CHANGE = "*/api/v1/auth/change-password";
const TEMPORARY = "temporary-pass-17";
const NEW_PASSWORD = "Harbour-Lantern-Ridge-58!";

async function setup() {
  const manager = await createSignedInSession({ must_change_password: true });
  const view = renderWithProviders(<ChangePasswordForm forced />, { manager });
  return { ...view, user: userEvent.setup() };
}

async function fill(
  user: ReturnType<typeof userEvent.setup>,
  values: { current?: string; next?: string; confirm?: string },
) {
  if (values.current !== undefined) {
    await user.type(screen.getByLabelText("Temporary password"), values.current);
  }
  if (values.next !== undefined)
    await user.type(screen.getByLabelText("New password"), values.next);
  if (values.confirm !== undefined) {
    await user.type(screen.getByLabelText("Confirm new password"), values.confirm);
  }
  await user.click(screen.getByRole("button", { name: "Change password" }));
}

describe("ChangePasswordForm (forced)", () => {
  it("explains why the user is here with a toast that stays until it is dismissed", async () => {
    const { toasts } = await setup();

    expect(
      screen.getByRole("heading", { level: 1, name: "Choose a new password" }),
    ).toBeInTheDocument();
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "info",
        sticky: true,
        message: "Your administrator set a temporary password. Choose a new one to continue.",
      }),
    );
  });

  it("removes that toast when the screen closes", async () => {
    const { toasts, unmount } = await setup();

    unmount();

    expect(toasts.dismissed).toContain("forced-password-change");
  });

  it("shows rule errors under the fields and sends nothing", async () => {
    const { user, toasts } = await setup();

    await fill(user, { current: TEMPORARY, next: "river-bank", confirm: "river-lane" });

    expect(screen.getByText("Use at least 12 characters.")).toBeInTheDocument();
    expect(screen.getByText("Passwords don't match.")).toBeInTheDocument();
    expect(toasts.shown.filter((toast) => toast.kind === "error")).toEqual([]);
  });

  it("rejects a new password that equals the current one", async () => {
    const { user } = await setup();

    await fill(user, { current: NEW_PASSWORD, next: NEW_PASSWORD, confirm: NEW_PASSWORD });

    expect(
      screen.getByText("Choose a password different from the current one."),
    ).toBeInTheDocument();
  });

  it("counts characters, not UTF-16 units, against the 128 limit", async () => {
    const { user } = await setup();

    await fill(user, { current: TEMPORARY, next: "😀".repeat(100), confirm: "😀".repeat(100) });

    expect(screen.queryByText(/at most 128/i)).not.toBeInTheDocument();
  });

  it("changes the password, confirms with a toast and leaves the forced state", async () => {
    let received: unknown;
    server.use(
      http.post(CHANGE, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(
          makeTokenResponse({ must_change_password: false }, "access-token-2"),
        );
      }),
    );
    const { user, manager, toasts } = await setup();

    await fill(user, { current: TEMPORARY, next: NEW_PASSWORD, confirm: NEW_PASSWORD });

    await waitFor(() => {
      expect(manager.getState()).toMatchObject({
        status: "signed_in",
        user: { must_change_password: false },
      });
    });
    expect(received).toEqual({ current_password: TEMPORARY, new_password: NEW_PASSWORD });
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "success",
        message: "Password changed. Your other devices were signed out.",
      }),
    );
  });

  it("shows a toast and marks the field when the current password is wrong", async () => {
    server.use(
      http.post(CHANGE, () =>
        HttpResponse.json(
          { code: "invalid_current_password", message: "Wrong password.", trace_id: "e5" },
          { status: 400 },
        ),
      ),
    );
    const { user, toasts } = await setup();

    await fill(user, { current: "not-the-one-123", next: NEW_PASSWORD, confirm: NEW_PASSWORD });

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({ kind: "error", message: "Your current password is incorrect." }),
      );
    });
    const field = screen.getByLabelText("Temporary password");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveFocus();
    expect(screen.getByLabelText("New password")).toHaveValue(NEW_PASSWORD);
  });

  it("shows a toast when the server cannot be reached and keeps what was typed", async () => {
    server.use(http.post(CHANGE, () => HttpResponse.error()));
    const { user, toasts } = await setup();

    await fill(user, { current: TEMPORARY, next: NEW_PASSWORD, confirm: NEW_PASSWORD });

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(screen.getByLabelText("Confirm new password")).toHaveValue(NEW_PASSWORD);
  });

  it("lets the user sign out instead", async () => {
    server.use(http.post("*/api/v1/auth/logout", () => new HttpResponse(null, { status: 204 })));
    const { user, manager } = await setup();

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    await waitFor(() => {
      expect(manager.getState()).toEqual({ status: "signed_out", reason: "logged_out" });
    });
  });
});

describe("ChangePasswordForm (inside a dialog)", () => {
  async function setupVoluntary() {
    const manager = await createSignedInSession();
    const view = renderWithProviders(<ChangePasswordForm inDialog />, { manager });
    return { ...view, user: userEvent.setup() };
  }

  it("asks for the current password, with no heading of its own, no first-login notice and no sign-out button", async () => {
    const { toasts } = await setupVoluntary();

    expect(screen.getByLabelText("Current password")).toBeInTheDocument();
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument();
    expect(toasts.shown).toEqual([]);
  });

  it("tells the parent when the password was changed, so the dialog can close", async () => {
    server.use(http.post(CHANGE, () => HttpResponse.json(makeTokenResponse({}, "access-token-8"))));
    const manager = await createSignedInSession();
    let changed = 0;
    renderWithProviders(
      <ChangePasswordForm
        inDialog
        onChanged={() => {
          changed += 1;
        }}
      />,
      { manager },
    );
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Current password"), "river-bank-lantern-42");
    await user.type(screen.getByLabelText("New password"), NEW_PASSWORD);
    await user.type(screen.getByLabelText("Confirm new password"), NEW_PASSWORD);

    await user.click(screen.getByRole("button", { name: "Change password" }));

    await waitFor(() => {
      expect(changed).toBe(1);
    });
  });

  it("does not tell the parent when the current password was wrong", async () => {
    server.use(
      http.post(CHANGE, () =>
        HttpResponse.json(
          { code: "invalid_current_password", message: "Wrong password.", trace_id: "e5" },
          { status: 400 },
        ),
      ),
    );
    const manager = await createSignedInSession();
    let changed = 0;
    const { toasts } = renderWithProviders(
      <ChangePasswordForm
        inDialog
        onChanged={() => {
          changed += 1;
        }}
      />,
      { manager },
    );
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Current password"), "not-the-one-123");
    await user.type(screen.getByLabelText("New password"), NEW_PASSWORD);
    await user.type(screen.getByLabelText("Confirm new password"), NEW_PASSWORD);

    await user.click(screen.getByRole("button", { name: "Change password" }));

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(changed).toBe(0);
  });

  it("clears the fields after the password changed", async () => {
    server.use(http.post(CHANGE, () => HttpResponse.json(makeTokenResponse({}, "access-token-9"))));
    const { user } = await setupVoluntary();
    await user.type(screen.getByLabelText("Current password"), "river-bank-lantern-42");
    await user.type(screen.getByLabelText("New password"), NEW_PASSWORD);
    await user.type(screen.getByLabelText("Confirm new password"), NEW_PASSWORD);

    await user.click(screen.getByRole("button", { name: "Change password" }));

    await waitFor(() => {
      expect(screen.getByLabelText("New password")).toHaveValue("");
    });
    expect(screen.getByLabelText("Current password")).toHaveValue("");
  });
});

describe("ChangePasswordForm instruction line", () => {
  it("tells a first-login user what to do, directly under the title", async () => {
    await setup();

    const title = screen.getByRole("heading", { level: 1, name: "Choose a new password" });
    const line = screen.getByText(
      "Enter your temporary password, then choose a new one to continue.",
    );
    expect(title.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});
