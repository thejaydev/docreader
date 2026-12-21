import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { makeTokenResponse } from "@/test/fixtures";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { VerifyCodeForm } from "../components/VerifyCodeForm";

const VERIFY = "*/api/v1/auth/register/verify";
const RESEND = "*/api/v1/auth/register/resend";
const EMAIL = "kavita.joshi@vnsgu.ac.in";

function setup(props: { resendAfterSeconds?: number; onBack?: () => void } = {}) {
  const view = renderWithProviders(
    <VerifyCodeForm
      email={EMAIL}
      expiresInSeconds={600}
      resendAfterSeconds={props.resendAfterSeconds ?? 60}
      onBack={props.onBack ?? (() => undefined)}
    />,
  );
  return { ...view, user: userEvent.setup() };
}

async function enterAndSubmit(user: ReturnType<typeof userEvent.setup>, code: string) {
  await user.type(screen.getByLabelText("Digit 1 of 6"), code);
  await user.click(screen.getByRole("button", { name: /verify and create account/i }));
}

describe("VerifyCodeForm", () => {
  it("shows where the code was sent and how long it works", () => {
    setup();

    expect(screen.getByRole("heading", { level: 1, name: "Enter your code" })).toBeInTheDocument();
    expect(screen.getByText(`${EMAIL}.`)).toBeInTheDocument();
    expect(screen.getByText(/works for 10 minutes/i)).toBeInTheDocument();
  });

  it("shows six boxes for the code, set up for one-time numeric codes", () => {
    setup();

    expect(screen.getByRole("group", { name: "Verification code" })).toBeInTheDocument();
    expect(screen.getAllByLabelText(/^Digit \d of 6$/)).toHaveLength(6);
    expect(screen.getByLabelText("Digit 1 of 6")).toHaveAttribute("autocomplete", "one-time-code");
  });

  it("says where the code went and how long it works in one sentence", () => {
    setup();

    const line = screen.getByText(/we sent a 6-digit code to/i);
    expect(line.tagName).toBe("P");
    expect(line).toHaveTextContent(`We sent a 6-digit code to ${EMAIL}. It works for 10 minutes.`);
    expect(screen.getByText(`${EMAIL}.`).tagName).toBe("STRONG");
  });

  it("keeps only the digits typed", async () => {
    const { user } = setup();

    await user.type(screen.getByLabelText("Digit 1 of 6"), "48a2-91 3");

    expect(
      [1, 2, 3, 4, 5, 6]
        .map((n) => screen.getByLabelText<HTMLInputElement>(`Digit ${n} of 6`).value)
        .join(""),
    ).toBe("482913");
  });

  it("accepts a pasted code", async () => {
    const { user } = setup();

    await user.click(screen.getByLabelText("Digit 1 of 6"));
    await user.paste("482913");

    expect(screen.getByLabelText("Digit 6 of 6")).toHaveValue("3");
  });

  it("asks for six digits and sends nothing when the code is short", async () => {
    const { user } = setup();

    await enterAndSubmit(user, "4829");

    expect(screen.getByText("Enter the 6-digit code.")).toBeInTheDocument();
  });

  it("creates the account with the code and signs the user in", async () => {
    let received: unknown;
    server.use(
      http.post(VERIFY, async ({ request }) => {
        received = await request.json();
        return HttpResponse.json(makeTokenResponse({ email: EMAIL, role: "user" }), {
          status: 201,
        });
      }),
    );
    const { user, manager, toasts } = setup();

    await enterAndSubmit(user, "482913");

    await waitFor(() => {
      expect(manager.getState().status).toBe("signed_in");
    });
    expect(received).toEqual({ email: EMAIL, code: "482913" });
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "success" }));
  });

  it("shows a wrong or expired code under the field, clears it and keeps the focus there", async () => {
    server.use(
      http.post(VERIFY, () =>
        HttpResponse.json(
          {
            code: "invalid_verification_code",
            message: "That code is wrong or has expired. Check the email, or ask for a new code.",
            trace_id: "t1",
          },
          { status: 400 },
        ),
      ),
    );
    const { user, toasts } = setup();

    await enterAndSubmit(user, "000000");

    expect(await screen.findByText(/wrong or has expired/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Digit 1 of 6")).toHaveValue("");
    expect(screen.getByLabelText("Digit 1 of 6")).toHaveFocus();
    expect(toasts.shown).toEqual([]);
  });

  it("warns with the wait time and disables the button after a rate limit", async () => {
    server.use(
      http.post(VERIFY, () =>
        HttpResponse.json(
          { code: "rate_limited", message: "Slow down.", trace_id: "t2" },
          { status: 429, headers: { "Retry-After": "20" } },
        ),
      ),
    );
    const { user } = setup();

    await enterAndSubmit(user, "482913");

    expect(await screen.findByRole("button", { name: "Try again in 0:20" })).toBeDisabled();
  });

  it("shows a toast and keeps the code when the server cannot be reached", async () => {
    server.use(http.post(VERIFY, () => HttpResponse.error()));
    const { user, toasts } = setup();

    await enterAndSubmit(user, "482913");

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(screen.getByLabelText("Digit 6 of 6")).toHaveValue("3");
  });

  it("makes the user wait before asking for another code", () => {
    setup({ resendAfterSeconds: 60 });

    expect(screen.getByRole("button", { name: "New code in 1:00" })).toBeDisabled();
  });

  it("asks for a new code, says so without confirming the address exists, and starts the wait again", async () => {
    server.use(
      http.post(RESEND, () =>
        HttpResponse.json({ expires_in_seconds: 600, resend_after_seconds: 60 }, { status: 202 }),
      ),
    );
    const { user, toasts } = setup({ resendAfterSeconds: 0 });

    await user.click(screen.getByRole("button", { name: "Send a new code" }));

    expect(await screen.findByRole("button", { name: "New code in 1:00" })).toBeDisabled();
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "info",
        message: "If a sign-up is waiting for this address, a new code is on its way.",
      }),
    );
  });

  it("tells the user when a new code could not be requested", async () => {
    server.use(http.post(RESEND, () => HttpResponse.error()));
    const { user, toasts } = setup({ resendAfterSeconds: 0 });

    await user.click(screen.getByRole("button", { name: "Send a new code" }));

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
  });

  it("goes back to change the email address", async () => {
    const onBack = vi.fn();
    const { user } = setup({ onBack });

    await user.click(screen.getByRole("button", { name: /use another email/i }));

    expect(onBack).toHaveBeenCalledTimes(1);
  });

  it("points a user who may already have an account to sign in or reset the password", () => {
    setup();

    expect(screen.getByRole("link", { name: "sign in" })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: "reset your password" })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });
});
