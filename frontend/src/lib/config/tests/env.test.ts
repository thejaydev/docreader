import { describe, expect, it } from "vitest";

import { ConfigError, parseEnv } from "../env";

describe("parseEnv", () => {
  it("accepts an API path that starts with a slash", () => {
    expect(parseEnv({ VITE_API_BASE_PATH: "/api/v1" })).toEqual({ VITE_API_BASE_PATH: "/api/v1" });
  });

  it("names the variable when it is missing", () => {
    expect(() => parseEnv({})).toThrow(/VITE_API_BASE_PATH: is required/);
  });

  it.each([
    "",
    "api/v1",
    "http://127.0.0.1:8000/api/v1",
    "/api/v1/",
    "/api v1",
    "//evil.example/api",
  ])("rejects the API path %j", (value) => {
    expect(() => parseEnv({ VITE_API_BASE_PATH: value })).toThrow(ConfigError);
    expect(() => parseEnv({ VITE_API_BASE_PATH: value })).toThrow(/VITE_API_BASE_PATH/);
  });

  it("drops variables the app does not declare", () => {
    const parsed = parseEnv({
      VITE_API_BASE_PATH: "/api/v1",
      BACKEND_ORIGIN: "http://127.0.0.1:8000",
    });
    expect(Object.keys(parsed)).toEqual(["VITE_API_BASE_PATH"]);
  });
});
