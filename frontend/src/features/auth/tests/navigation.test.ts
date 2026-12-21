import { describe, expect, it } from "vitest";

import { loginPathFor, safeNextPath } from "../navigation";

describe("safeNextPath", () => {
  it.each(["/change-password", "/users?page=2", "/documents/12#page-4"])(
    "keeps the in-app path %s",
    (path) => {
      expect(safeNextPath(path)).toBe(path);
    },
  );

  it.each([
    null,
    "",
    "https://evil.example/login",
    "//evil.example/path",
    "/\\evil.example",
    "javascript:alert(1)",
    "users",
    "/path with spaces",
    "/login",
    "/login?next=/users",
  ])("falls back to the home page for %j", (value) => {
    expect(safeNextPath(value)).toBe("/");
  });
});

describe("loginPathFor", () => {
  it("goes to a plain login page from the home page", () => {
    expect(loginPathFor("/", "")).toBe("/login");
  });

  it("remembers the path and query so the user returns there", () => {
    expect(loginPathFor("/users", "?page=2")).toBe("/login?next=%2Fusers%3Fpage%3D2");
  });
});
