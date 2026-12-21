import { describe, expect, it } from "vitest";

import { VARIANT_MOTION } from "../dialogMotion";

describe("centred dialog animation", () => {
  it.each(["hidden", "shown"] as const)(
    "only fades and scales when %s, so it never appears away from the centre",
    (state) => {
      expect(Object.keys(VARIANT_MOTION.center[state])).toEqual(["opacity", "scale"]);
    },
  );
});
