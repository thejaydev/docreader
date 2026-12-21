import { z } from "zod";

const buildSchema = z.object({
  id: z.uuid(),
  state: z.enum(["queued", "running", "ready", "failed"]),
  model: z.string(),
  chunk_total: z.number().int(),
  chunk_done: z.number().int(),
  entity_count: z.number().int(),
  relation_count: z.number().int(),
  dropped_type: z.number().int(),
  dropped_ends: z.number().int(),
  dropped_quote: z.number().int(),
  unreadable: z.number().int(),
  error_code: z.string().nullable(),
  error_message: z.string().nullable(),
  created_at: z.string(),
  finished_at: z.string().nullable(),
});

export const graphStatusSchema = z.object({
  status: z.enum(["none", "queued", "running", "ready", "failed"]),
  usable: z.boolean(),
  out_of_date: z.boolean(),
  build: buildSchema.nullable(),
});

export const relationPageSchema = z.object({
  items: z.array(
    z.object({
      id: z.uuid(),
      source_name: z.string(),
      relation: z.string(),
      target_name: z.string(),
      document_name: z.string(),
      page: z.number().int(),
      quote: z.string(),
    }),
  ),
  next_cursor: z.string().nullable(),
});

export type GraphBuild = z.infer<typeof buildSchema>;
export type GraphStatus = z.infer<typeof graphStatusSchema>;
export { buildSchema as graphBuildSchema };
