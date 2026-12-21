import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PasswordChecklist } from "../password-checklist";

function statusOf(label: string): string {
  const item = within(screen.getByRole("list", { name: "Password requirements" }))
    .getByText(new RegExp(label))
    .closest("li");
  return item?.textContent ?? "";
}

describe("PasswordChecklist", () => {
  it("lists all five requirements, none done, for an empty password", () => {
    render(<PasswordChecklist value="" />);

    expect(within(screen.getByRole("list")).getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getAllByText("(not done yet)")).toHaveLength(5);
  });

  it("marks each requirement as it is met, and says so to screen readers", () => {
    render(<PasswordChecklist value="harbourlantern" />);

    expect(statusOf("lowercase")).toContain("(done)");
    expect(statusOf("12 to 128")).toContain("(done)");
    expect(statusOf("uppercase")).toContain("(not done yet)");
    expect(statusOf("number")).toContain("(not done yet)");
    expect(statusOf("special")).toContain("(not done yet)");
  });

  it("shows everything done for a strong password", () => {
    render(<PasswordChecklist value="Harbour-Lantern-58!" />);

    expect(screen.getAllByText("(done)")).toHaveLength(5);
    expect(screen.queryByText("(not done yet)")).not.toBeInTheDocument();
  });
});
