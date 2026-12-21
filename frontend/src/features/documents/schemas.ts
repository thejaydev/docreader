import { z } from "zod";

import { stepSchema } from "@/lib/steps";

const indexStatusSchema = z.enum(["ready", "indexing", "failed", "needs_reindex"]);

const documentSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  size_bytes: z.number(),
  page_count: z.number(),
  created_at: z.string(),
  status: indexStatusSchema,
  error_code: z.string().nullable(),
  job_id: z.uuid().nullable(),
  indexed_pages: z.number().nullable(),
});

const projectDocumentSchema = documentSchema.extend({ index_status: indexStatusSchema });

export const projectDocumentPageSchema = z.object({
  items: z.array(projectDocumentSchema),
  next_cursor: z.string().nullable(),
});

export const indexingSchema = z.object({ document: documentSchema });

export const uploadLimitsSchema = z.object({ max_upload_mb: z.number() });

const graphTraceSchema = z.object({
  seeds: z.array(z.string()),
  edges: z.array(
    z.object({
      source: z.string(),
      relation: z.string(),
      target: z.string(),
      document_name: z.string(),
      page: z.number(),
      quote: z.string(),
      hops: z.number().int(),
    }),
  ),
});

export const searchSchema = z.object({
  steps: z.array(stepSchema).default([]),
  // Only a Graph RAG search has one: what it found in the question and where it walked.
  graph: graphTraceSchema.nullable().default(null),
  results: z.array(
    z.object({
      document_id: z.uuid(),
      document_name: z.string(),
      page: z.number(),
      text: z.string(),
      // Null for a whole page the agent read, which no search ranked.
      distance: z.number().nullable(),
      semantic_rank: z.number().int().positive().nullable(),
      keyword_rank: z.number().int().positive().nullable(),
      rerank_score: z.number().nullable(),
    }),
  ),
});

export type GraphTraceData = z.infer<typeof graphTraceSchema>;
export type ProjectDocument = z.infer<typeof projectDocumentSchema>;
