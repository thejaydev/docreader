import { X } from "lucide-react";
import { useEffect, useId, useRef } from "react";
import type { ClipboardEvent, KeyboardEvent, RefObject } from "react";

import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

interface OtpInputProps {
  label: string;
  length: number;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  readOnly?: boolean;
  firstBoxRef?: RefObject<HTMLInputElement | null>;
}

function digitsOf(text: string): string {
  return text.replace(/\D/g, "");
}

export function OtpInput({
  label,
  length,
  value,
  onChange,
  error,
  readOnly = false,
  firstBoxRef,
}: OtpInputProps) {
  const id = useId();
  const messageId = `${id}-message`;
  const boxes = useRef<(HTMLInputElement | null)[]>([]);

  const focusAfterRender = useRef<number | null>(null);

  function focusBox(index: number) {
    boxes.current[Math.max(0, Math.min(length - 1, index))]?.focus();
  }

  function focusAfterUpdate(index: number) {
    focusAfterRender.current = index;
  }

  useEffect(() => {
    if (focusAfterRender.current !== null) {
      focusBox(focusAfterRender.current);
      focusAfterRender.current = null;
    }
  });

  function replaceFrom(index: number, digits: string) {
    const next = (value.slice(0, index) + digits).slice(0, length);
    onChange(next);
    focusAfterUpdate(Math.min(next.length, length - 1));
  }

  function handleChange(index: number, raw: string) {
    const digits = digitsOf(raw);
    const existing = value[index] ?? "";
    if (digits === "") {
      onChange(value.slice(0, index) + value.slice(index + 1));
      return;
    }
    if (digits.length === 2 && existing !== "") {
      const typed = digits.replace(existing, "") || digits.slice(-1);
      onChange(value.slice(0, index) + typed.slice(0, 1) + value.slice(index + 1));
      focusAfterUpdate(index + 1);
      return;
    }
    if (digits.length > 1) {
      replaceFrom(index, digits);
      return;
    }
    onChange((value.slice(0, index) + digits + value.slice(index + 1)).slice(0, length));
    focusAfterUpdate(index + 1);
  }

  function handleKeyDown(index: number, event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Backspace" && (value[index] ?? "") === "") {
      event.preventDefault();
      if (index > 0) {
        onChange(value.slice(0, index - 1) + value.slice(index));
        focusAfterUpdate(index - 1);
      }
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      focusBox(index - 1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      focusBox(index + 1);
    }
  }

  function handlePaste(index: number, event: ClipboardEvent<HTMLInputElement>) {
    const digits = digitsOf(event.clipboardData.getData("text"));
    if (digits === "") return;
    event.preventDefault();
    replaceFrom(index, digits);
  }

  return (
    <div className="space-y-2">
      <Label id={`${id}-label`}>{label}</Label>
      <div
        role="group"
        aria-labelledby={`${id}-label`}
        aria-describedby={error === undefined ? undefined : messageId}
        className="grid grid-cols-6 gap-2"
      >
        {Array.from({ length }, (_, index) => (
          <input
            key={index}
            ref={(element) => {
              boxes.current[index] = element;
              if (index === 0 && firstBoxRef) firstBoxRef.current = element;
            }}
            aria-label={`Digit ${index + 1} of ${length}`}
            aria-invalid={error !== undefined}
            inputMode="numeric"
            autoComplete="one-time-code"
            readOnly={readOnly}
            value={value[index] ?? ""}
            onChange={(event) => {
              handleChange(index, event.target.value);
            }}
            onKeyDown={(event) => {
              handleKeyDown(index, event);
            }}
            onPaste={(event) => {
              handlePaste(index, event);
            }}
            onFocus={(event) => {
              if (index > value.length) focusBox(value.length);
              else event.target.select();
            }}
            className={cn(
              "h-12 min-w-0 border-2 bg-card text-center text-xl font-bold text-card-foreground outline-none read-only:bg-muted read-only:text-muted-foreground",
              error === undefined ? "border-input" : "border-destructive shadow-hard-destructive",
            )}
          />
        ))}
      </div>
      {error !== undefined && (
        <p id={messageId} className="flex items-center gap-1.5 text-xs font-bold text-destructive">
          <X aria-hidden="true" className="size-3.5 shrink-0" />
          {error}
        </p>
      )}
    </div>
  );
}
