import { z } from "zod";

import { apiRequest } from "@/lib/api/client";

const count = z.number().int().nonnegative();

const adminStatsSchema = z.object({
  users: count,
  active_users: count,
  admins: count,
  documents: count,
});

export function getAdminStats(signal: AbortSignal) {
  return apiRequest("/admin/stats", adminStatsSchema, { signal });
}
