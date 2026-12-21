import { describe, expect, it } from "vitest";

import { newPasswordSchema, passwordChecks } from "../passwordRules";

function unmet(value: string): string[] {
  return passwordChecks(value)
    .filter((check) => !check.met)
    .map((check) => check.id);
}

function firstMessage(value: string): string | undefined {
  const result = newPasswordSchema.safeParse(value);
  return result.success ? undefined : result.error.issues[0]?.message;
}

describe("passwordChecks", () => {
  it("passes a password that meets every rule", () => {
    expect(unmet("Harbour-Lantern-58!")).toEqual([]);
  });

  it("reports everything missing for an empty password", () => {
    expect(unmet("")).toEqual(["length", "lowercase", "uppercase", "number", "special"]);
  });

  it.each([
    ["HARBOUR-LANTERN-58!", "lowercase"],
    ["harbour-lantern-58!", "uppercase"],
    ["Harbour-Lantern-Quiet!", "number"],
    ["HarbourLantern5858", "special"],
  ])("flags %s as missing %s", (value, id) => {
    expect(unmet(value)).toEqual([id]);
  });

  it("does not treat a space as a special character", () => {
    expect(unmet("Harbour Lantern 58")).toEqual(["special"]);
  });

  it("accepts letters of other alphabets and counts emoji as one character", () => {
    expect(unmet("Привет мир 58!")).toEqual([]);
    expect(unmet("Aa1!" + "😀".repeat(8))).toEqual([]);
  });

  it("does not count a caseless letter as upper or lower case", () => {
    expect(unmet("日本語のパスワード58!x")).toEqual(["uppercase"]);
  });

  it("stops at 128 characters", () => {
    expect(unmet("Aa1!" + "a".repeat(124))).toEqual([]);
    expect(unmet("Aa1!" + "a".repeat(125))).toEqual(["length"]);
  });
});

describe("newPasswordSchema", () => {
  it("names the first thing missing, length before character kinds", () => {
    expect(firstMessage("short")).toBe("Use at least 12 characters.");
    expect(firstMessage("harbour-lantern-58")).toBe("Add an uppercase letter.");
    expect(firstMessage("Harbour-Lantern-Quiet")).toBe("Add a number.");
    expect(firstMessage("HarbourLantern5858")).toBe(
      "Add a special character, such as ! @ # $ or -.",
    );
  });

  it("accepts a strong password", () => {
    expect(firstMessage("Harbour-Lantern-58!")).toBeUndefined();
  });
});
