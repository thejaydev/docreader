import { z } from "zod";

const TRANSIENT_STATUSES: ReadonlySet<number> = new Set([502, 503, 504]);

export const errorBodySchema = z.object({
  code: z.string(),
  message: z.string(),
  trace_id: z.string(),
  field_errors: z.array(z.object({ field: z.string(), message: z.string() })).nullish(),
});

export interface FieldError {
  field: string;
  message: string;
}

interface ApiErrorInit {
  status: number;
  code: string;
  message: string;
  traceId: string | null;
  fieldErrors?: FieldError[];
  retryAfterSeconds?: number | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly traceId: string | null;
  readonly fieldErrors: FieldError[];
  readonly retryAfterSeconds: number | null;

  constructor(init: ApiErrorInit) {
    super(init.message);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.traceId = init.traceId;
    this.fieldErrors = init.fieldErrors ?? [];
    this.retryAfterSeconds = init.retryAfterSeconds ?? null;
  }
}

export class NetworkError extends Error {
  constructor(path: string, options?: ErrorOptions) {
    super(`Could not reach the server for ${path}.`, options);
    this.name = "NetworkError";
  }
}

export class ResponseShapeError extends Error {
  constructor(path: string, fields: string[] = []) {
    const where = fields.length > 0 ? ` Fields: ${fields.join(", ")}.` : "";
    super(`The server's response for ${path} was not in the expected format.${where}`);
    this.name = "ResponseShapeError";
  }
}

export function isTransientError(error: unknown): boolean {
  if (error instanceof NetworkError) return true;
  return error instanceof ApiError && TRANSIENT_STATUSES.has(error.status);
}
