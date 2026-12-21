import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "../ToastProvider";
import { useToast } from "../toast";
import type { ToastInput } from "../toast";

function Trigger({ inputs }: { inputs: ToastInput[] }) {
  const toasts = useToast();
  return (
    <button
      type="button"
      onClick={() => {
        inputs.forEach((input) => toasts.show(input));
      }}
    >
      Show
    </button>
  );
}

function setup(inputs: ToastInput[]) {
  render(
    <ToastProvider>
      <Trigger inputs={inputs} />
    </ToastProvider>,
  );
  return userEvent.setup();
}

afterEach(() => {
  vi.useRealTimers();
});

describe("ToastProvider", () => {
  it("shows the message and a reference line", async () => {
    const user = setup([
      { kind: "error", message: "Something went wrong.", reference: "7d3a90e1" },
    ]);

    await user.click(screen.getByRole("button", { name: "Show" }));

    expect(await screen.findByText("Something went wrong.")).toBeInTheDocument();
    expect(screen.getByText("Ref: 7d3a90e1")).toBeInTheDocument();
  });

  it("closes a toast with its Dismiss button", async () => {
    const user = setup([{ kind: "success", message: "Password changed." }]);
    await user.click(screen.getByRole("button", { name: "Show" }));

    await user.click(await screen.findByRole("button", { name: "Dismiss" }));

    expect(screen.queryByText("Password changed.")).not.toBeInTheDocument();
  });

  it("replaces a toast that has the same id instead of stacking a copy", async () => {
    const user = setup([
      { id: "rate", kind: "warning", message: "Try again in 0:42." },
      { id: "rate", kind: "warning", message: "Try again in 0:41." },
    ]);

    await user.click(screen.getByRole("button", { name: "Show" }));

    expect(await screen.findByText("Try again in 0:41.")).toBeInTheDocument();
    expect(screen.queryByText("Try again in 0:42.")).not.toBeInTheDocument();
  });

  it("shows at most three toasts, dropping the oldest", async () => {
    const user = setup(
      ["one", "two", "three", "four"].map((word) => ({ kind: "info" as const, message: word })),
    );

    await user.click(screen.getByRole("button", { name: "Show" }));

    expect(await screen.findByText("four")).toBeInTheDocument();
    expect(screen.queryByText("one")).not.toBeInTheDocument();
    expect(screen.getByText("two")).toBeInTheDocument();
  });

  it("runs the action and closes the toast", async () => {
    const onSelect = vi.fn();
    const user = setup([
      {
        kind: "error",
        message: "Can't reach the server.",
        action: { label: "Try again", onSelect },
      },
    ]);
    await user.click(screen.getByRole("button", { name: "Show" }));

    await user.click(await screen.findByRole("button", { name: "Try again" }));

    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Can't reach the server.")).not.toBeInTheDocument();
  });

  it("removes a success toast on its own after five seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    render(
      <ToastProvider>
        <Trigger inputs={[{ kind: "success", message: "Saved." }]} />
      </ToastProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Show" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5100);
    });

    expect(screen.queryByText("Saved.")).not.toBeInTheDocument();
  });

  it("keeps a sticky toast until the user dismisses it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    render(
      <ToastProvider>
        <Trigger inputs={[{ kind: "info", message: "Choose a new password.", sticky: true }]} />
      </ToastProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Show" }));
    await screen.findByText("Choose a new password.");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });

    expect(screen.getByText("Choose a new password.")).toBeInTheDocument();
  });
});
