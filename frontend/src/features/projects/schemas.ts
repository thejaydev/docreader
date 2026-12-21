import { z } from "zod";

import { strategySchema } from "@/lib/strategy";

export const projectSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  description: z.string(),
  default_strategy: strategySchema,
  created_at: z.string(),
  updated_at: z.string(),
});

export const projectPageSchema = z.object({
  items: z.array(projectSchema),
  next_cursor: z.string().nullable(),
});

export const projectSettingsSchema = z.object({
  chunk_size: z.number(),
  chunk_overlap: z.number(),
  top_k: z.number(),
  temperature: z.number(),
  settings_version: z.number(),
  updated_at: z.string(),
});

const rangeSchema = z.object({ min: z.number(), max: z.number() });

export const settingDefaultsSchema = z.object({
  defaults: z.object({
    chunk_size: z.number(),
    chunk_overlap: z.number(),
    top_k: z.number(),
    temperature: z.number(),
  }),
  limits: z.object({
    chunk_size: rangeSchema,
    chunk_overlap: z.object({ min: z.number(), max_share_of_chunk_size: z.number() }),
    top_k: rangeSchema,
    temperature: rangeSchema,
  }),
  strategies: z.array(z.string()),
});

export type Project = z.infer<typeof projectSchema>;
export type ProjectSettings = z.infer<typeof projectSettingsSchema>;
export type SettingDefaults = z.infer<typeof settingDefaultsSchema>;
