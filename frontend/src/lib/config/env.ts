import { z } from "zod";

const API_BASE_PATH_PATTERN = /^\/(?!\/)[A-Za-z0-9/_-]*[A-Za-z0-9_-]$/;

const envSchema = z.object({
  VITE_API_BASE_PATH: z
    .string({ error: "is required" })
    .regex(
      API_BASE_PATH_PATTERN,
      "must be a path such as /api/v1: it starts with a slash, has no scheme and no trailing slash",
    ),
});

export type Env = z.infer<typeof envSchema>;

export class ConfigError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ConfigError";
  }
}

export function parseEnv(raw: unknown): Env {
  const result = envSchema.safeParse(raw);
  if (!result.success) {
    const problems = result.error.issues
      .map((issue) => `${issue.path.join(".")}: ${issue.message}`)
      .join("; ");
    throw new ConfigError(`Invalid frontend configuration. ${problems}`);
  }
  return result.data;
}

let cachedEnv: Env | undefined;

export function getEnv(): Env {
  cachedEnv ??= parseEnv(import.meta.env);
  return cachedEnv;
}
