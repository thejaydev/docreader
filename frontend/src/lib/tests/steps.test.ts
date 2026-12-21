import { describe, expect, it } from "vitest";

import { describeStep, stepsSummary } from "../steps";

const step = (action: string, input: string, result: string, seconds = 0.4) => ({
  number: 1,
  action,
  input,
  result,
  seconds,
});

describe("describeStep", () => {
  it.each([
    [
      "search",
      "transect spacing",
      "4 new passages",
      "Searched “transect spacing” · 4 new passages",
    ],
    ["search", "storage", "1 new passages", "Searched “storage” · 1 new passage"],
    [
      "read_page",
      "handbook.pdf, page 3",
      "1 new passages",
      "Read handbook.pdf, page 3 · 1 new passage",
    ],
    ["list_documents", "", "2 documents", "Listed the documents · 2 documents"],
    ["check", "", "supported", "Checked draft · supported by the sources"],
    ["check", "", "partly found", "Checked draft · part is still missing"],
    ["check", "", "not found yet", "Checked draft · not found yet"],
    ["check", "", "not supported", "Checked draft · not supported"],
    [
      "search",
      "storage",
      "rejected: already done",
      "Skipped a search for “storage” · already tried",
    ],
    [
      "read_page",
      "handbook.pdf, page 9",
      "rejected: no such page",
      "Skipped reading handbook.pdf, page 9 · no such page",
    ],
    ["stop", "", "repeated call", "Stopped: it was repeating itself"],
    ["stop", "", "tool call limit", "Stopped: step limit reached"],
    ["stop", "", "time limit", "Stopped: time limit reached"],
    ["stop", "", "unreadable choice", "Stopped: couldn't read the model's choice"],
  ])("words a %s step (%s, %s)", (action, input, result, words) => {
    expect(describeStep(step(action, input, result))).toBe(words);
  });

  it("counts the steps and adds up their time", () => {
    const steps = [step("search", "a", "1 new passages", 1.2), step("check", "", "supported", 2.1)];

    expect(stepsSummary(steps)).toBe("2 steps · 3 s");
    expect(stepsSummary([step("check", "", "supported", 0.2)])).toBe("1 step · under 1 s");
  });
});
