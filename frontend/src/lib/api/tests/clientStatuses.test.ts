import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { z } from "zod";

import { server } from "@/test/server";

import { apiRequest } from "../client";
import { ApiError } from "../errors";

const READY = "*/api/v1/health/ready";
const readySchema = z.object({ status: z.enum(["ready", "degraded", "not_ready"]) });

describe("apiRequest with accepted statuses", () => {
  it("returns the body of an accepted non-2xx status", async () => {
    server.use(http.get(READY, () => HttpResponse.json({ status: "not_ready" }, { status: 503 })));

    const report = await apiRequest("/health/ready", readySchema, { okStatuses: [503] });

    expect(report).toEqual({ status: "not_ready" });
  });

  it("still fails for a status that was not accepted", async () => {
    server.use(
      http.get(READY, () =>
        HttpResponse.json(
          { code: "forbidden", message: "Not allowed.", trace_id: "f1" },
          { status: 403 },
        ),
      ),
    );

    await expect(
      apiRequest("/health/ready", readySchema, { okStatuses: [503] }),
    ).rejects.toBeInstanceOf(ApiError);
  });
});
