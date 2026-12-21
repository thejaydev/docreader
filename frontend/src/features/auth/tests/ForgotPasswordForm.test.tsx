import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ForgotPasswordForm } from "../components/ForgotPasswordForm";

const FORGOT = "*/api/v1/auth/forgot-password";
const EMAIL = "priya.shah@vnsgu.ac.in";

function setup() {
  return { ...renderWithProviders(<ForgotPasswordForm />), user: userEvent.setup() };
}

async function submit(user: ReturnType<typeof userEvent.setup>, email = EMAIL) {
  await user.type(screen.getByLabelText("Email"), email);
  await user.click(screen.getByRole("button", { name: /send reset link/i }));
}

describe("ForgotPasswordForm", () => {
  it("rejects an invalid address without sending anything", async () => {
    const { user } = setup();

    await submit(user, "priya.shah@");

    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
  });

  it("says a link is on its way without revealing whether the account exists", async () => {
    let received: unknown;
    server.use(
      http.post(FORGOT, async ({ request }) => {
        received = await request.json();
        return new HttpResponse(null, { status: 202 });
      }),
    );
    const { user } = setup();

    await submit(user, `  ${EMAIL}  `);

    expect(await screen.findByRole("heading", { name: "Check your email" })).toBeInTheDocument();
    expect(screen.getByText(/if an account exists for/i)).toHaveTextContent(EMAIL);
    expect(received).toEqual({ email: EMAIL });
    expect(screen.getByRole("link", { name: /back to sign in/i })).toHaveAttribute(
      "href",
      "/login",
    );
  });

  it("shows the server's reason as a toast when email is not set up", async () => {
    server.use(
      http.post(FORGOT, () =>
        HttpResponse.json(
          {
            code: "password_reset_unavailable",
            message: "Password reset by email is not set up.",
            trace_id: "t1",
          },
          { status: 503 },
        ),
      ),
    );
    const { user, toasts } = setup();

    await submit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(
        expect.objectContaining({
          kind: "error",
          message: "Password reset by email is not set up.",
        }),
      );
    });
    expect(screen.getByLabelText("Email")).toHaveValue(EMAIL);
  });

  it("warns with the wait time and disables the button after a rate limit", async () => {
    server.use(
      http.post(FORGOT, () =>
        HttpResponse.json(
          { code: "rate_limited", message: "Slow down.", trace_id: "t2" },
          { status: 429, headers: { "Retry-After": "45" } },
        ),
      ),
    );
    const { user } = setup();

    await submit(user);

    expect(await screen.findByRole("button", { name: "Try again in 0:45" })).toBeDisabled();
  });

  it("shows a toast when the server cannot be reached", async () => {
    server.use(http.post(FORGOT, () => HttpResponse.error()));
    const { user, toasts } = setup();

    await submit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
  });
});
