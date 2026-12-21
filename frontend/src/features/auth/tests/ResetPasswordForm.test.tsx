import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { useLocation, useNavigate } from "react-router";
import { describe, expect, it } from "vitest";

import { createSignedInSession, renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ResetPasswordForm } from "../components/ResetPasswordForm";

const RESET = "*/api/v1/auth/reset-password";
const TOKEN = "kT3mQz9RvX1pWb7YcNd4HfLs8AeJg2UoZi5Tt0QxMn6";
const NEW_PASSWORD = "Harbour-Lantern-Ridge-58!";

function Where() {
  const location = useLocation();
  return <p data-testid="where">{`${location.pathname}${location.search}${location.hash}`}</p>;
}

function setup(path = `/reset-password#token=${TOKEN}`) {
  const view = renderWithProviders(
    <>
      <ResetPasswordForm />
      <Where />
    </>,
    { path },
  );
  return { ...view, user: userEvent.setup() };
}

async function fillAndSubmit(
  user: ReturnType<typeof userEvent.setup>,
  password = NEW_PASSWORD,
  confirm = password,
) {
  await user.type(screen.getByLabelText("New password"), password);
  await user.type(screen.getByLabelText("Confirm new password"), confirm);
  await user.click(screen.getByRole("button", { name: /reset password/i }));
}

describe("ResetPasswordForm", () => {
  it("shows the form for a link with a token and removes the token from the address", async () => {
    setup();

    expect(screen.getByRole("heading", { level: 1, name: "Reset password" })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent(/^\/reset-password$/);
    });
  });

  it.each(["/reset-password", "/reset-password#token=short", "/reset-password#other=1"])(
    "says the link is not valid when %s has no usable token",
    (path) => {
      setup(path);

      expect(screen.getByRole("heading", { name: "Link not valid" })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /request a new link/i })).toHaveAttribute(
        "href",
        "/forgot-password",
      );
    },
  );

  it("shows rule errors under the fields and sends nothing", async () => {
    const { user } = setup();

    await fillAndSubmit(user, "short", "other");

    expect(screen.getByText("Use at least 12 characters.")).toBeInTheDocument();
    expect(screen.getByText("Passwords don't match.")).toBeInTheDocument();
  });

  it("resets the password, confirms with a toast and goes to sign in", async () => {
    let received: unknown;
    server.use(
      http.post(RESET, async ({ request }) => {
        received = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(screen.getByTestId("where")).toHaveTextContent("/login");
    });
    expect(received).toEqual({ token: TOKEN, new_password: NEW_PASSWORD });
    expect(toasts.shown).toContainEqual(
      expect.objectContaining({
        kind: "success",
        message: "Password reset. Sign in with your new password.",
      }),
    );
  });

  it("ends a session that was open in this browser, since the server ended it", async () => {
    server.use(
      http.post(RESET, () => new HttpResponse(null, { status: 204 })),
      http.post("*/api/v1/auth/logout", () => new HttpResponse(null, { status: 204 })),
    );
    const manager = await createSignedInSession();
    const { user } = {
      ...renderWithProviders(<ResetPasswordForm />, {
        manager,
        path: `/reset-password#token=${TOKEN}`,
      }),
      user: userEvent.setup(),
    };

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(manager.getState()).toEqual({ status: "signed_out", reason: "logged_out" });
    });
  });

  it("replaces the form with a not-valid message when the server refuses the link", async () => {
    server.use(
      http.post(RESET, () =>
        HttpResponse.json(
          {
            code: "invalid_reset_token",
            message: "This reset link is invalid or has expired.",
            trace_id: "t1",
          },
          { status: 400 },
        ),
      ),
    );
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    expect(await screen.findByRole("heading", { name: "Link not valid" })).toBeInTheDocument();
    expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
  });

  it("keeps what was typed when the server cannot be reached", async () => {
    server.use(http.post(RESET, () => HttpResponse.error()));
    const { user, toasts } = setup();

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(toasts.shown).toContainEqual(expect.objectContaining({ kind: "error" }));
    });
    expect(screen.getByLabelText("New password")).toHaveValue(NEW_PASSWORD);
  });

  it("warns with the wait time after a rate limit", async () => {
    server.use(
      http.post(RESET, () =>
        HttpResponse.json(
          { code: "rate_limited", message: "Slow down.", trace_id: "t3" },
          { status: 429, headers: { "Retry-After": "20" } },
        ),
      ),
    );
    const { user } = setup();

    await fillAndSubmit(user);

    expect(await screen.findByRole("button", { name: "Try again in 0:20" })).toBeDisabled();
  });
});

describe("ResetPasswordForm when a link arrives while the page is open", () => {
  function Arrives() {
    const navigate = useNavigate();
    return (
      <button
        type="button"
        onClick={() => {
          void navigate(`/reset-password#token=${TOKEN}`);
        }}
      >
        Open the emailed link
      </button>
    );
  }

  it("shows the form when a valid token is added to an open page that had none", async () => {
    renderWithProviders(
      <>
        <ResetPasswordForm />
        <Arrives />
      </>,
      { path: "/reset-password" },
    );
    expect(screen.getByRole("heading", { name: "Link not valid" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Open the emailed link" }));

    expect(await screen.findByRole("heading", { name: "Reset password" })).toBeInTheDocument();
  });
});
