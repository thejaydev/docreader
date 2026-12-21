import { SendHorizontal, Square } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { formatWait } from "@/lib/hooks/useCountdown";

import { MAX_QUESTION_LENGTH } from "../schemas";

interface ComposerProps {
  disabled: boolean;
  answering: boolean;
  /** Seconds until the server accepts another question; 0 when it will now. */
  waitSeconds: number;
  onAsk: (content: string) => Promise<boolean>;
  onStop: () => void;
}

export function Composer({ disabled, answering, waitSeconds, onAsk, onStop }: ComposerProps) {
  const [draft, setDraft] = useState("");
  const inputId = useId();
  const ready = !disabled && !answering && waitSeconds === 0 && draft.trim() !== "";

  async function submit() {
    if (!ready) return;
    const content = draft.trim();
    setDraft("");
    // A refused question comes back, unless something new has been typed meanwhile.
    if (!(await onAsk(content))) setDraft((current) => current || content);
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <div className="flex items-end gap-2 border-2 border-foreground bg-card p-2">
        <label htmlFor={inputId} className="sr-only">
          Your question
        </label>
        <textarea
          id={inputId}
          rows={1}
          value={draft}
          maxLength={MAX_QUESTION_LENGTH}
          disabled={disabled}
          readOnly={answering}
          placeholder={
            answering ? "Wait for the answer to finish…" : "Ask about this project's sources…"
          }
          className="field-sizing-content max-h-40 min-h-11 flex-1 resize-none bg-transparent px-2 py-3 text-sm focus-visible:outline-2"
          onChange={(event) => {
            setDraft(event.target.value);
          }}
          onKeyDown={(event) => {
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            void submit();
          }}
        />
        {answering ? (
          <Button type="button" size="icon" aria-label="Stop" title="Stop" onClick={onStop}>
            <Square aria-hidden="true" />
          </Button>
        ) : waitSeconds > 0 ? (
          <Button type="submit" disabled>
            Wait {formatWait(waitSeconds)}
          </Button>
        ) : (
          <Button type="submit" size="icon" aria-label="Send" title="Send" disabled={!ready}>
            <SendHorizontal aria-hidden="true" />
          </Button>
        )}
      </div>
    </form>
  );
}
