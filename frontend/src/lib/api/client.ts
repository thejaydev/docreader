import type { z } from "zod";

import { getEnv } from "@/lib/config/env";

import { getAuthBridge } from "./authBridge";
import { ApiError, errorBodySchema, NetworkError, ResponseShapeError } from "./errors";

type HttpMethod = "GET" | "POST" | "PATCH" | "DELETE";

interface RequestOptions {
  method?: HttpMethod;
  body?: unknown;
  signal?: AbortSignal;
  auth?: boolean;
  okStatuses?: readonly number[];
}

const TOKEN_REJECTED_CODES: ReadonlySet<string> = new Set([
  "not_authenticated",
  "token_invalid",
  "token_expired",
]);

function isAbort(error: unknown): boolean {
  return (
    typeof error === "object" && error !== null && "name" in error && error.name === "AbortError"
  );
}

function isTokenRejection(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401 && TOKEN_REJECTED_CODES.has(error.code);
}

function readRetryAfterSeconds(response: Response): number | null {
  const seconds = Number.parseInt(response.headers.get("retry-after") ?? "", 10);
  return Number.isNaN(seconds) ? null : seconds;
}

function toApiError(response: Response, payload: unknown): ApiError {
  const traceHeader = response.headers.get("x-trace-id");
  const retryAfterSeconds = readRetryAfterSeconds(response);
  const body = errorBodySchema.safeParse(payload);
  if (!body.success) {
    return new ApiError({
      status: response.status,
      code: "unexpected_response",
      message: "The server sent an unexpected response.",
      traceId: traceHeader,
      retryAfterSeconds,
    });
  }
  return new ApiError({
    status: response.status,
    code: body.data.code,
    message: body.data.message,
    traceId: body.data.trace_id,
    fieldErrors: body.data.field_errors ?? [],
    retryAfterSeconds,
  });
}

async function send(
  path: string,
  options: RequestOptions,
  accessToken: string | null,
  accept: string,
): Promise<Response> {
  const { method = "GET", signal } = options;
  const body = options.body;
  const url = new URL(`${getEnv().VITE_API_BASE_PATH}${path}`, window.location.origin);
  const headers: Record<string, string> = { Accept: accept };
  // The browser sets the multipart type and boundary itself.
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (accessToken !== null) headers.Authorization = `Bearer ${accessToken}`;

  try {
    return await fetch(url, {
      method,
      headers,
      body: isForm ? body : body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (cause) {
    if (isAbort(cause)) throw cause;
    throw new NetworkError(path, { cause });
  }
}

async function execute<TSchema extends z.ZodType>(
  path: string,
  schema: TSchema,
  options: RequestOptions,
  accessToken: string | null,
): Promise<z.infer<TSchema>> {
  const response = await send(path, options, accessToken, "application/json");
  const payload: unknown = await response.json().catch(() => undefined);
  const acceptedAnyway = options.okStatuses?.includes(response.status) ?? false;
  if (!response.ok && !acceptedAnyway) throw toApiError(response, payload);

  const parsed = schema.safeParse(payload);
  if (!parsed.success) {
    const fields = parsed.error.issues.map((issue) => issue.path.join("."));
    throw new ResponseShapeError(path, fields);
  }
  return parsed.data;
}

async function openStream(
  path: string,
  options: RequestOptions,
  accessToken: string | null,
): Promise<ReadableStream<Uint8Array>> {
  const response = await send(path, options, accessToken, "text/event-stream");
  if (!response.ok) {
    throw toApiError(response, await response.json().catch(() => undefined));
  }
  if (response.body === null) throw new ResponseShapeError(path, ["body"]);
  return response.body;
}

/** Runs a request with the current token, once more with a fresh one if it was rejected. */
async function withSession<TResult>(
  useAuth: boolean,
  run: (accessToken: string | null) => Promise<TResult>,
): Promise<TResult> {
  const bridge = useAuth ? getAuthBridge() : null;
  try {
    return await run(bridge?.getAccessToken() ?? null);
  } catch (error) {
    if (bridge === null || !isTokenRejection(error)) throw error;
    if (!(await bridge.refreshAccessToken())) throw error;
    return run(bridge.getAccessToken());
  }
}

export function apiRequest<TSchema extends z.ZodType>(
  path: string,
  schema: TSchema,
  options: RequestOptions = {},
): Promise<z.infer<TSchema>> {
  return withSession(options.auth !== false, (accessToken) =>
    execute(path, schema, options, accessToken),
  );
}

/** A POST answered with a stream of events rather than one JSON body. */
export function apiStream(
  path: string,
  body: unknown,
  signal: AbortSignal,
): Promise<ReadableStream<Uint8Array>> {
  return withSession(true, (accessToken) =>
    openStream(path, { method: "POST", body, signal }, accessToken),
  );
}
