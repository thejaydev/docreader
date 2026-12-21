import { MutationObserver } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import { createQueryClient, STATS_KEY } from "../queryClient";

describe("workspace counts", () => {
  it("are fetched again after anything is created or deleted", async () => {
    const client = createQueryClient();
    client.setQueryData(STATS_KEY, { projects: 1 });

    await new MutationObserver(client, { mutationFn: () => Promise.resolve("created") }).mutate();

    expect(client.getQueryState(STATS_KEY)?.isInvalidated).toBe(true);
  });
});
