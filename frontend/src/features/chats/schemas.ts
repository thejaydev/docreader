import { z } from "zod";

import { stepSchema } from "@/lib/steps";
import { strategySchema } from "@/lib/strategy";

export const chatSchema = z.object({
  id: z.uuid(),
  project_id: z.uuid(),
  title: z.string(),
  created_at: z.string(),
  updated_at: z.string(),
});

export const chatPageSchema = z.object({
  items: z.array(chatSchema),
  next_cursor: z.string().nullable(),
});

export type Chat = z.infer<typeof chatSchema>;

export const MAX_QUESTION_LENGTH = 4000;

export const sourceSchema = z.object({
  number: z.number().int().positive(),
  document_id: z.uuid(),
  document_name: z.string(),
  page: z.number().int(),
  excerpt: z.string(),
});

export const messageSchema = z.object({
  id: z.string(),
  role: z.enum(["user", "assistant"]),
  content: z.string(),
  status: z.enum(["streaming", "complete", "stopped", "failed", "no_sources"]),
  error_code: z.string().nullable(),
  // Absent on questions and on answers written before this was recorded.
  strategy: strategySchema.nullable().default(null),
  sources: z.array(sourceSchema),
  // Only agentic answers have any.
  steps: z.array(stepSchema).default([]),
  created_at: z.string(),
});

export const messagePageSchema = z.object({
  items: z.array(messageSchema),
  next_cursor: z.string().nullable(),
});

export const sourcesEventSchema = z.object({ sources: z.array(sourceSchema) });
export const tokenEventSchema = z.object({ text: z.string() });
export const errorEventSchema = z.object({ answer: messageSchema.nullable() });

export type Source = z.infer<typeof sourceSchema>;
export type Message = z.infer<typeof messageSchema>;
export type MessagePage = z.infer<typeof messagePageSchema>;
