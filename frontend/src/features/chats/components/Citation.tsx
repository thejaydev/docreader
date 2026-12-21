import { Popover } from "radix-ui";
import { useEffect, useId, useRef, useState } from "react";

import type { Source } from "../schemas";

const CLOSE_DELAY_MS = 150;

/** A source number that shows where it came from on hover, focus or tap. */
export function Citation({ source }: { source: Source }) {
  const [open, setOpen] = useState(false);
  const closing = useRef<number | undefined>(undefined);
  const tooltipId = useId();

  useEffect(
    () => () => {
      window.clearTimeout(closing.current);
    },
    [],
  );

  function show() {
    window.clearTimeout(closing.current);
    setOpen(true);
  }
  // A short delay lets the pointer travel from the number into the tooltip.
  function hideSoon() {
    window.clearTimeout(closing.current);
    closing.current = window.setTimeout(() => {
      setOpen(false);
    }, CLOSE_DELAY_MS);
  }

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Anchor asChild>
        <button
          type="button"
          aria-label={`Source ${String(source.number)}`}
          aria-describedby={open ? tooltipId : undefined}
          className="mx-0.5 inline-flex min-h-6 min-w-6 items-center justify-center border border-foreground px-1 align-baseline text-xs font-bold hover:bg-foreground hover:text-background"
          onClick={show}
          onFocus={show}
          onBlur={hideSoon}
          onPointerEnter={show}
          onPointerLeave={hideSoon}
        >
          {source.number}
        </button>
      </Popover.Anchor>
      <Popover.Portal>
        <Popover.Content
          id={tooltipId}
          role="tooltip"
          side="top"
          collisionPadding={8}
          sideOffset={6}
          className="z-50 w-80 max-w-[calc(100vw-1rem)] space-y-2 border-2 border-foreground bg-popover p-3 text-popover-foreground shadow-hard"
          onOpenAutoFocus={(event) => {
            event.preventDefault();
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
          }}
          onPointerEnter={show}
          onPointerLeave={hideSoon}
        >
          <p className="text-xs font-bold break-words">
            {source.document_name} · page {source.page}
          </p>
          <p className="max-h-40 overflow-y-auto text-xs break-words whitespace-pre-wrap">
            {source.excerpt}
          </p>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
