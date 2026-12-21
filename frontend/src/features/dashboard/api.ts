import { z } from "zod";

import { apiRequest } from "@/lib/api/client";

const count = z.number().int().nonnegative();

const statsSchema = z.object({ projects: count, documents: count, chat_sessions: count });

export function getStats(signal: AbortSignal) {
  return apiRequest("/stats", statsSchema, { signal });
}
