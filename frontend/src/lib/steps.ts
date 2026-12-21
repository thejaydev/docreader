import { z } from "zod";

/** One thing the agent did. The server never sends the model's reasoning. */
export const stepSchema = z.object({
  number: z.number().int().positive(),
  action: z.string(),
  input: z.string(),
  result: z.string(),
  seconds: z.number().nonnegative(),
});

export type AgentStep = z.infer<typeof stepSchema>;

const VERDICTS: Record<string, string> = {
  supported: "supported by the sources",
  "partly found": "part is still missing",
};

const REFUSED: Record<string, string> = { "already done": "already tried" };

const STOPS: Record<string, string> = {
  "repeated call": "it was repeating itself",
  "tool call limit": "step limit reached",
  "time limit": "time limit reached",
  "unreadable choice": "couldn't read the model's choice",
};

function found(result: string): string {
  return result === "1 new passages" ? "1 new passage" : result;
}

function skipped(action: string, input: string): string {
  if (action === "search") return `a search for “${input}”`;
  if (action === "read_page") return `reading ${input}`;
  return "a step";
}

/** A step in the words a user reads. */
export function describeStep({ action, input, result }: AgentStep): string {
  if (action === "stop") return `Stopped: ${STOPS[result] ?? result}`;
  if (action === "check") return `Checked draft · ${VERDICTS[result] ?? result}`;
  if (result.startsWith("rejected: ")) {
    const reason = result.slice("rejected: ".length);
    return `Skipped ${skipped(action, input)} · ${REFUSED[reason] ?? reason}`;
  }
  if (action === "search") return `Searched “${input}” · ${found(result)}`;
  if (action === "read_page") return `Read ${input} · ${found(result)}`;
  if (action === "list_documents") return `Listed the documents · ${result}`;
  return `${action} · ${result}`;
}

export function stepsSummary(steps: AgentStep[]): string {
  const seconds = steps.reduce((total, step) => total + step.seconds, 0);
  const count = `${steps.length.toString()} ${steps.length === 1 ? "step" : "steps"}`;
  return `${count} · ${seconds < 1 ? "under 1" : Math.round(seconds).toString()} s`;
}
