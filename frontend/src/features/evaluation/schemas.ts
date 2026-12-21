import { z } from "zod";

import { stepSchema } from "@/lib/steps";
import { strategySchema } from "@/lib/strategy";

const count = z.number().int().nonnegative();
const share = z.number().min(0).max(1);

const datasetSchema = z.object({
  id: z.string(),
  title: z.string(),
  description: z.string(),
  question_count: count,
  page_count: count.nullable(),
  approved: z.boolean(),
  builtin: z.boolean(),
});

export const datasetListSchema = z.object({ items: z.array(datasetSchema) });

export const caseSchema = z.object({
  id: z.string(),
  question: z.string(),
  reference: z.string(),
  reference_pages: z.array(count),
  unanswerable: z.boolean(),
});

export const datasetDetailSchema = datasetSchema.extend({ cases: z.array(caseSchema) });

const scoresSchema = z.object({
  scored: count,
  precision: share,
  recall: share,
  f1: share,
  hit_rate: share,
  mrr: share,
});

const answerScoresSchema = z.object({
  answered: count,
  cited_rate: share,
  right_page_rate: share,
  mean_seconds: z.number().nonnegative().nullable(),
});

const metricSchema = z.object({
  name: z.string(),
  mean: share.nullable(),
  scored: count,
  failed: count,
});

const refusalsSchema = z.object({
  unanswerable: count,
  refused_correctly: count,
  answerable: count,
  wrongly_refused: count,
});

export const runSchema = z.object({
  id: z.uuid(),
  dataset_id: z.string(),
  chunk_size: count,
  chunk_overlap: count,
  top_k: count,
  strategy: strategySchema,
  state: z.enum(["queued", "running", "completed", "failed", "cancelled"]),
  error_code: z.string().nullable(),
  with_answers: z.boolean(),
  answer_model: z.string().nullable(),
  answers: answerScoresSchema.nullable(),
  with_ragas: z.boolean(),
  judge_model: z.string().nullable(),
  judged_cases: count,
  ragas: z.array(metricSchema).nullable(),
  refusals: refusalsSchema.nullable(),
  max_distance: z.number().nullable(),
  min_rerank_score: z.number().nullable(),
  mean_steps: z.number().nonnegative().nullable().default(null),
  total_cases: count,
  completed_cases: count,
  created_at: z.string(),
  scores: scoresSchema.nullable(),
});

export const runListSchema = z.object({ items: z.array(runSchema) });

const resultSchema = z.object({
  case_id: z.string(),
  question: z.string(),
  unanswerable: z.boolean(),
  refused: z.boolean().nullable(),
  precision: share.nullable(),
  recall: share.nullable(),
  f1: share.nullable(),
  hit: z.boolean().nullable(),
  reciprocal_rank: share.nullable(),
  cited: z.boolean().nullable(),
  cited_right_page: z.boolean().nullable(),
  seconds: z.number().nonnegative().nullable(),
  ragas: z.record(z.string(), share.nullable()).nullable(),
});

export const runDetailSchema = runSchema.extend({ cases: z.array(resultSchema) });

export const resultDetailSchema = resultSchema.extend({
  reference: z.string(),
  reference_pages: z.array(count),
  retrieved: z.array(z.object({ page: count, distance: z.number().nullable(), text: z.string() })),
  answer: z.string().nullable(),
  cited_pages: z.array(count).nullable(),
  citations_valid: z.boolean().nullable(),
  steps: z.array(stepSchema).default([]),
});

export type Run = z.infer<typeof runSchema>;
export type RunDetail = z.infer<typeof runDetailSchema>;
export type ResultDetail = z.infer<typeof resultDetailSchema>;
export type Dataset = z.infer<typeof datasetSchema>;
export type DatasetDetail = z.infer<typeof datasetDetailSchema>;
export type Case = z.infer<typeof caseSchema>;
