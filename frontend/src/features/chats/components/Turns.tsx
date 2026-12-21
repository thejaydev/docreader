import { Copy } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { StepsDisclosure } from "@/components/ui/AgentSteps";
import { Button } from "@/components/ui/button";
import { stepsSummary } from "@/lib/steps";

import type { Message } from "../schemas";
import { AnswerText } from "./AnswerText";

const FAILURES: Record<string, string> = {
  model_unavailable: "The local model isn't responding. Check that Ollama is running.",
  search_unavailable: "Search isn't available right now.",
  strategy_unavailable: "This chat's retrieval strategy isn't available. Choose another.",
  graph_not_ready: "This project has no knowledge graph yet. Build it from the Sources tab.",
  interrupted: "The server restarted before the answer was finished.",
};

export function QuestionBubble({ content }: { content: string }) {
  return (
    <div className="ml-auto max-w-[85%] border-2 border-foreground bg-muted p-3">
      <span className="sr-only">You asked: </span>
      <p className="text-sm break-words whitespace-pre-wrap">{content}</p>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="ghost"
      size="sm"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
        });
      }}
    >
      <Copy aria-hidden="true" />
      {copied ? "Copied" : "Copy"}
    </Button>
  );
}

interface AnswerTurnProps {
  message: Message;
  projectPath: string;
  onRetry?: () => void;
}

export function AnswerTurn({ message, projectPath, onRetry }: AnswerTurnProps) {
  const { status, content } = message;
  return (
    <div className="space-y-2">
      <span className="sr-only">Answer: </span>
      {content && (
        <AnswerText
          content={content}
          sources={message.sources}
          listUncited={status === "complete" || status === "stopped"}
        />
      )}
      {status === "streaming" && <p className="text-sm text-muted-foreground">Still writing…</p>}
      {status === "stopped" && <p className="text-xs font-bold uppercase">Stopped</p>}
      {status === "no_sources" && (
        <Link to={`${projectPath}?tab=sources`} className="text-sm underline">
          Add sources
        </Link>
      )}
      {status === "failed" && (
        <p className="text-sm text-destructive">
          {FAILURES[message.error_code ?? ""] ?? "The answer couldn't be finished."}
        </p>
      )}
      {status === "failed" && message.error_code === "graph_not_ready" && (
        <Link to={`${projectPath}?tab=sources`} className="text-sm underline">
          Go to Sources
        </Link>
      )}
      {message.steps.length > 0 && (
        <StepsDisclosure
          steps={message.steps}
          title={`How Veda found this · ${stepsSummary(message.steps)}`}
        />
      )}
      <div className="flex flex-wrap gap-2">
        {content && status !== "no_sources" && <CopyButton text={content} />}
        {status === "failed" && onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
    </div>
  );
}
