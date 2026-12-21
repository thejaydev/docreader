import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { RegisterForm } from "../components/RegisterForm";

const REGISTER = "*/api/v1/auth/register";
const EMAIL = "kavita.joshi@vnsgu.ac.in";
const PASSWORD = "Lantern-Ridge-Harbour-58!";
const STARTED = { expires_in_seconds: 600, resend_after_seconds: 60 };

function setup() {
  return { ...renderWithProviders(<RegisterForm />), user: userEvent.setup() };
}

async function fillAndSubmit(
  user: ReturnType<typeof userEvent.setup>,
  values: { email?: string; password?: string; confirm?: string } = {},
) {
  const { email = EMAIL, password = PASSWORD, confirm = password } = values;
  await user.type(screen.getByLabelText("Email"), email);
  await user.type(screen.getByLabelText("Password"), password);
  await user.type(screen.getByLabelText("Confirm password"), confirm);
  await user.click(screen.getByRole("button", { name: /^continue$/i }));
}

function failWith(status: number, body: object, headers: Record<string, string> = {}) {
  server.use(http.post(REGISTER, () => HttpResponse.json(body, { status, headers })));
}

describe("RegisterForm (step one: details)", () => {
  it("shows a heading, labelled fields and a link back to sign in", () => {
    setup();

    expect(screen.getByRole("heading", { level: 1, name: "Create account" })).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("autocomplete", "new-password");
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });

  it("says a code will be emailed to confirm the address", () => {
    setup();

    expect(screen.getByText(/email you a code/i)).toBeInTheDocument();
  });

  it("ticks the requirements off as the password is typed", async () => {
    const { user } = setup();
    const list = screen.getByRole("list", { name: "Password requirements" });
    expect(within(list).getAllByText("(not done yet)")).toHaveLength(5);

    await user.type(screen.getByLabelText("Password"), "Lantern-Ridge-58!");

    expect(within(list).getAllByText("(done)")).toHaveLength(5);
  });

  it("names the missing kind of character under the field and sends nothing", async () => {
    const { user, toasts } = setup();

    await fillAndSubmit(user, { password: "lantern-ridge-harbour-58" });

    expect(screen.getByText("Add an uppercase letter.")).toBeInTheDocument();
    expect(toasts.shown).toEqual([]);
  });

  it("shows field errors under the fields and sends nothing", async () => {
    const { user, toasts } = setup();

    await fillAndSubmit(user, { email: "kavita.joshi@", password: "short", confirm: "other" });

    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Use at least 12 characters.")).toBeInTheDocument();
    expect(screen.getByText("Passwords don't match.")).toBeInTheDocument();
    expect(toasts.shown).toEqual([]);
  });

  it("sends only an email and a password, then asks for the emailed code instead of signing in", async () => {
    let received: unknown;
    server.use(
      http.post(REGISTER, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(STARTED, { status: 202 });
      }),
    );
    const { user, manager } = setup();

    await fillAndSubmit(user, { email: `  ${EMAIL}  ` });

    expect(await screen.findByRole("heading", { name: "Enter your code" })).toBeInTheDocument();
    expect(received).toEqual({ email: EMAIL, password: PASSWORD });
    expect(screen.getByText(`${EMAIL}.`)).toBeInTheDocument();
    expect(manager.getState().status).toBe("restoring");
  });

  it("returns to the details with the email kept when the user wants another address", async () => {
    server.use(http.post(REGISTER, () => HttpResponse.json(STARTED, { status: 202 })));
    const { user } = setup();
    await fillAndSubmit(user);
    await screen.findByRole("heading", { name: "Enter your code" });

    await user.click(screen.getByRole("button", { name: /use another email/i }));

    expect(screen.getByRole("heading", { name: "Create account" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue(EMAIL);
  });

  it("warns with the wait time and disables the button after a rate limit", async () => {
    failWith(
      429,
      { code: "rate_limited", message: "Slow down.", trace_id: "t2" },
      { "Retry-After": "30" },
    );
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    expect(await screen.findByRole("button", { name: "Try again in 0:30" })).toBeDisabled();
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "warning" }));
  });

  it("tells the user when registration was switched off meanwhile", async () => {
    failWith(403, {
      code: "registration_disabled",
      message: "Self-registration is turned off.",
      trace_id: "t3",
    });
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({ kind: "error", message: "Self-registration is turned off." }),
      );
    });
  });

  it("tells the user when email is not set up", async () => {
    failWith(503, {
      code: "email_unavailable",
      message: "Email delivery is not set up. Ask an administrator for an account.",
      trace_id: "t4",
    });
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(screen.getByRole("heading", { name: "Create account" })).toBeInTheDocument();
  });

  it("tells the user plainly when the server cannot send email, and stays on the details", async () => {
    failWith(503, {
      code: "email_delivery_failed",
      message: "We couldn't send the email right now. Try again in a few minutes.",
      trace_id: "t5",
    });
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({
          kind: "error",
          message: "We couldn't send the email right now. Try again in a few minutes.",
        }),
      );
    });
    expect(screen.getByRole("heading", { name: "Create account" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue(EMAIL);
  });

  it("shows a toast and keeps what was typed when the server cannot be reached", async () => {
    server.use(http.post(REGISTER, () => HttpResponse.error()));
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(screen.getByLabelText("Email")).toHaveValue(EMAIL);
    expect(screen.getByLabelText("Confirm password")).toHaveValue(PASSWORD);
  });
});
