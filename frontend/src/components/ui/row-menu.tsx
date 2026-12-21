import { MoreHorizontal } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { DropdownMenu } from "radix-ui";
import { useRef, useState } from "react";

import { duration, easing } from "@/lib/motion";

export interface RowMenuItem {
  label: string;
  icon: LucideIcon;
  onSelect: () => void;
}

/** A "..." button that opens a short list of actions. */
export function RowMenu({ label, items }: { label: string; items: RowMenuItem[] }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  // Run only once the menu has gone, so a dialog it opens can hand focus back to the button.
  const chosen = useRef<(() => void) | null>(null);
  return (
    <DropdownMenu.Root modal={false} open={open} onOpenChange={setOpen}>
      <DropdownMenu.Trigger
        ref={trigger}
        aria-label={label}
        title="Options"
        className="grid size-10 shrink-0 place-items-center hover:bg-foreground hover:text-background"
      >
        <MoreHorizontal aria-hidden="true" className="size-4" />
      </DropdownMenu.Trigger>
      <AnimatePresence>
        {open && (
          <DropdownMenu.Portal key="menu" forceMount>
            <DropdownMenu.Content
              asChild
              forceMount
              align="end"
              onCloseAutoFocus={(event) => {
                const action = chosen.current;
                if (action === null) return;
                chosen.current = null;
                event.preventDefault();
                trigger.current?.focus();
                action();
              }}
            >
              <m.div
                className="z-50 min-w-36 origin-top-right border-2 border-foreground bg-card text-card-foreground shadow-hard"
                initial={{ opacity: 0, scale: 0.9, y: -4 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.9, y: -4 }}
                transition={{ duration: duration.fast, ease: easing.enter }}
              >
                {items.map(({ label: itemLabel, icon: Icon, onSelect }) => (
                  <DropdownMenu.Item
                    key={itemLabel}
                    onSelect={() => {
                      chosen.current = onSelect;
                    }}
                    className="flex min-h-10 cursor-pointer items-center gap-2 px-3 text-sm outline-none data-[highlighted]:bg-foreground data-[highlighted]:text-background"
                  >
                    <Icon aria-hidden="true" className="size-4" />
                    {itemLabel}
                  </DropdownMenu.Item>
                ))}
              </m.div>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        )}
      </AnimatePresence>
    </DropdownMenu.Root>
  );
}
