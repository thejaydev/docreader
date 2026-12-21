import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { OtpInput } from "../otp-input";

function Harness({ initial = "", error }: { initial?: string; error?: string }) {
  const [value, setValue] = useState(initial);
  return (
    <>
      <OtpInput
        label="Verification code"
        length={6}
        value={value}
        onChange={setValue}
        error={error}
      />
      <output data-testid="value">{value}</output>
    </>
  );
}

const box = (n: number) => screen.getByLabelText(`Digit ${n} of 6`);
const value = () => screen.getByTestId("value").textContent;

describe("OtpInput", () => {
  it("shows six labelled boxes in a group named after the field", () => {
    render(<Harness />);

    const group = screen.getByRole("group", { name: "Verification code" });
    expect(group).toBeInTheDocument();
    expect(screen.getAllByLabelText(/^Digit \d of 6$/)).toHaveLength(6);
    expect(box(1)).toHaveAttribute("inputmode", "numeric");
    expect(box(1)).toHaveAttribute("autocomplete", "one-time-code");
  });

  it("moves to the next box after each digit", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(box(1));
    await user.keyboard("48");

    expect(value()).toBe("48");
    expect(box(3)).toHaveFocus();
  });

  it("types a whole code across the boxes", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.type(box(1), "482913");

    expect(value()).toBe("482913");
    expect([1, 2, 3, 4, 5, 6].map((n) => (box(n) as HTMLInputElement).value).join("")).toBe(
      "482913",
    );
  });

  it("ignores letters and symbols", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.type(box(1), "4a-8 x");

    expect(value()).toBe("48");
  });

  it("deletes the last digit with Backspace and steps back when a box is empty", async () => {
    const user = userEvent.setup();
    render(<Harness initial="48" />);

    await user.click(box(3));
    await user.keyboard("{Backspace}");

    expect(value()).toBe("4");
    expect(box(2)).toHaveFocus();
  });

  it("replaces a digit typed over an earlier box", async () => {
    const user = userEvent.setup();
    render(<Harness initial="482913" />);

    await user.click(box(2));
    await user.keyboard("7");

    expect(value()).toBe("472913");
  });

  it("moves between boxes with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<Harness initial="4829" />);

    await user.click(box(3));
    await user.keyboard("{ArrowLeft}");
    expect(box(2)).toHaveFocus();
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(box(4)).toHaveFocus();
  });

  it("fills every box from a pasted code, ignoring spaces and dashes", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.click(box(1));
    await user.paste("482 913");

    expect(value()).toBe("482913");
    expect(box(6)).toHaveFocus();
  });

  it("takes an autofilled whole code that lands in one box", () => {
    render(<Harness />);

    fireEvent.change(box(1), { target: { value: "482913" } });

    expect(value()).toBe("482913");
  });

  it("will not let the user skip ahead past the first empty box", async () => {
    const user = userEvent.setup();
    render(<Harness initial="48" />);

    await user.click(box(5));

    expect(box(3)).toHaveFocus();
  });

  it("marks every box invalid and shows the message, linked to the group", () => {
    render(<Harness error="That code is wrong." />);

    expect(screen.getByText("That code is wrong.")).toBeInTheDocument();
    expect(box(1)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("group", { name: "Verification code" })).toHaveAccessibleDescription(
      "That code is wrong.",
    );
  });
});
