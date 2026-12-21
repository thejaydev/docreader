import { z } from "zod";

export const healthCheckSchema = z.object({
  name: z.string(),
  status: z.enum(["pass", "warn", "fail"]),
  detail: z.string(),
  remediation: z.string().nullish(),
});

export const readinessSchema = z.object({
  status: z.enum(["ready", "degraded", "not_ready"]),
  checks: z.array(healthCheckSchema),
});

export const modelsSchema = z.object({
  ollama_reachable: z.boolean(),
  installed_ollama_models: z.array(z.string()),
  models: z.array(
    z.object({
      role: z.enum(["answer", "judge", "embedding"]),
      name: z.string(),
      ready: z.boolean(),
    }),
  ),
});

export const configSchema = z.object({
  app_env: z.string(),
  answer_model: z.string(),
  judge_model: z.string(),
  embedding_model: z.string(),
  embedding_device: z.string(),
  max_request_bytes: z.number(),
  ollama_timeout_seconds: z.number(),
});

export type Readiness = z.infer<typeof readinessSchema>;
export type HealthCheck = z.infer<typeof healthCheckSchema>;
export type ModelsReport = z.infer<typeof modelsSchema>;
export type AppConfig = z.infer<typeof configSchema>;
