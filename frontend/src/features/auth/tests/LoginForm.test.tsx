import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { makeTokenResponse } from "@/test/fixtures";
import { renderWithProviders } from "@/test/render";
import type { AuthOptionsFixture } from "@/test/render";
import { server } from "@/test/server";

import { LoginForm } from "../components/LoginForm";

const LOGIN = "*/api/v1/auth/login";
const EMAIL = "meera.iyer@vnsgu.ac.in";
const PASSWORD = "river-bank-lantern-42";

function setup(authOptions?: AuthOptionsFixture) {
  const view = renderWithProviders(<LoginForm />, { authOptions });
  return { ...view, user: userEvent.setup() };
}

async function fillAndSubmit(
  user: ReturnType<typeof userEvent.setup>,
  email = EMAIL,
  password = PASSWORD,
) {
  await user.type(screen.getByLabelText("Email"), email);
  await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: /^sign in$/i }));
}

function failWith(status: number, body: object, headers: Record<string, string> = {}) {
  server.use(http.post(LOGIN, () => HttpResponse.json(body, { status, headers })));
}

describe("LoginForm", () => {
  it("shows a heading, labelled fields and a Sign in button", () => {
    setup();

    expect(screen.getByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("autocomplete", "username");
    expect(screen.getByLabelText("Password")).toHaveAttribute("autocomplete", "current-password");
    expect(screen.getByRole("button", { name: /^sign in$/i })).toBeEnabled();
  });

  it("puts the focus in the email field when it opens", () => {
    setup();

    expect(screen.getByLabelText("Email")).toHaveFocus();
  });

  it("shows field errors under the fields and sends nothing when both are empty", async () => {
    const { user, toasts } = setup();

    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(screen.getByText("Enter your email.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(toasts.shown).toEqual([]);
  });

  it("rejects an email address that is not valid", async () => {
    const { user } = setup();

    await fillAndSubmit(user, "meera.iyer@");

    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
  });

  it("signs in and sends the trimmed email address", async () => {
    let received: unknown;
    server.use(
      http.post(LOGIN, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(makeTokenResponse());
      }),
    );
    const { user, manager } = setup();

    await fillAndSubmit(user, `  ${EMAIL}  `);

    await waitFor(() => {
      expect(manager.getState().status).toBe("signed_in");
    });
    expect(received).toEqual({ email: EMAIL, password: PASSWORD });
  });

  it("shows a toast for wrong credentials, keeps the email and clears the password", async () => {
    failWith(401, {
      code: "invalid_credentials",
      message: "Email or password is incorrect.",
      trace_id: "c3",
    });
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({ kind: "error", message: "Email or password is incorrect." }),
      );
    });
    expect(screen.getByLabelText("Email")).toHaveValue(EMAIL);
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText("Password")).toHaveFocus();
    expect(screen.queryByText("Email or password is incorrect.")).not.toBeInTheDocument();
  });

  it("warns with the wait time and disables the button after a rate limit", async () => {
    failWith(
      429,
      { code: "rate_limited", message: "Too many attempts.", trace_id: "d4" },
      { "Retry-After": "42" },
    );
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    expect(await screen.findByRole("button", { name: "Try again in 0:42" })).toBeDisabled();
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "warning",
        message: "Too many attempts. Try again in 0:42.",
      }),
    );
  });

  it("tells the user to start the backend when the server cannot be reached", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.error()));
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({
          kind: "error",
          message: "Can't reach the server. Check that the backend is running.",
        }),
      );
    });
    expect(screen.getByLabelText("Email")).toHaveValue(EMAIL);
    expect(screen.getByLabelText("Password")).toHaveValue(PASSWORD);
  });

  it("shows the reference ID when the server fails", async () => {
    failWith(500, {
      code: "internal_error",
      message: "Something went wrong.",
      trace_id: "7d3a90e1",
    });
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({ kind: "error", reference: "7d3a90e1" }),
      );
    });
  });

  it("blocks a second submit while the first is running", async () => {
    let calls = 0;
    server.use(
      http.post(LOGIN, async () => {
        calls += 1;
        await delay(50);
        return HttpResponse.json(makeTokenResponse());
      }),
    );
    const { user, manager } = setup();
    await user.type(screen.getByLabelText("Email"), EMAIL);
    await user.type(screen.getByLabelText("Password"), `${PASSWORD}{Enter}`);

    const busyButton = await screen.findByRole("button", { name: /signing in/i });
    expect(busyButton).toBeDisabled();
    expect(screen.getByLabelText("Email")).toHaveAttribute("readonly");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(manager.getState().status).toBe("signed_in");
    });
    expect(calls).toBe(1);
  });

  it("shows and hides the password", async () => {
    const { user } = setup();
    const toggle = screen.getByRole("button", { name: "Show password" });

    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    await user.click(toggle);

    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "text");
    expect(toggle).toHaveAttribute("aria-pressed", "true");
  });
});

describe("LoginForm links", () => {
  it("puts the small forgot-password link directly under the password field, before the button", async () => {
    setup({ registration_enabled: true, password_reset_enabled: true });

    const forgot = await screen.findByRole("link", { name: "Forgot your password?" });
    const password = screen.getByLabelText("Password");
    const button = screen.getByRole("button", { name: /^sign in$/i });

    expect(forgot).toHaveAttribute("href", "/forgot-password");
    expect(
      password.compareDocumentPosition(forgot) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(forgot.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('asks "Don\'t have an account? Sign up" below the button', async () => {
    setup({ registration_enabled: true, password_reset_enabled: true });

    const signUp = await screen.findByRole("link", { name: "Sign up" });

    expect(signUp).toHaveAttribute("href", "/register");
    expect(screen.getByText(/don't have an account/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /^sign in$/i }).compareDocumentPosition(signUp) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("hides sign-up and points to an administrator when the server says both are off", async () => {
    setup({ registration_enabled: false, password_reset_enabled: false });

    expect(await screen.findByText(/ask an administrator to reset it/i)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Sign up" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Forgot your password?" })).not.toBeInTheDocument();
  });

  it("still shows both links when the server's feature list cannot be read", async () => {
    server.use(http.get("*/api/v1/auth/options", () => HttpResponse.error()));
    renderWithProviders(<LoginForm />);

    expect(await screen.findByRole("link", { name: "Sign up" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Forgot your password?" })).toBeInTheDocument();
  });
});
