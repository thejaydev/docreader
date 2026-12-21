import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { MotionGlobalConfig } from "motion/react";
import { afterAll, afterEach, beforeAll } from "vitest";

import { setAuthBridge } from "@/lib/api/authBridge";

import { server } from "./server";

beforeAll(() => {
  // jsdom has no pointer capture; Radix calls these on pointer events.
  Element.prototype.hasPointerCapture = () => false;
  Element.prototype.setPointerCapture = () => undefined;
  Element.prototype.releasePointerCapture = () => undefined;
  window.scrollTo = () => undefined;
  MotionGlobalConfig.skipAnimations = true;
  server.listen({ onUnhandledFrame: "error" });
});

afterEach(() => {
  cleanup();
  setAuthBridge(null);
  server.resetHandlers();
});

afterAll(() => {
  server.close();
});
