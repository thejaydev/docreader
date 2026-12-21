import { X } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { Dialog as DialogPrimitive } from "radix-ui";
import { createContext, useContext, useRef, useState } from "react";
import type { ComponentProps } from "react";

import { duration, easing } from "@/lib/motion";
import { cn } from "@/lib/utils";

import { VARIANT_MOTION } from "./dialogMotion";

/** Lets the content stay mounted long enough to animate out. */
const DialogOpenContext = createContext(false);

function Dialog({
  open,
  defaultOpen = false,
  onOpenChange,
  ...props
}: ComponentProps<typeof DialogPrimitive.Root>) {
  const [ownOpen, setOwnOpen] = useState(defaultOpen);
  const shown = open ?? ownOpen;
  return (
    <DialogOpenContext value={shown}>
      <DialogPrimitive.Root
        {...props}
        open={shown}
        onOpenChange={(next) => {
          setOwnOpen(next);
          onOpenChange?.(next);
        }}
      />
    </DialogOpenContext>
  );
}

const DialogTrigger = DialogPrimitive.Trigger;
const DialogClose = DialogPrimitive.Close;

type DialogContentProps = ComponentProps<typeof DialogPrimitive.Content> & {
  variant?: "center" | "drawer";
};

const VARIANT_CLASSES = {
  center:
    "top-1/2 left-1/2 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 overflow-y-auto border-2 p-6 shadow-hard-lg",
  drawer: "inset-y-0 left-0 w-72 max-w-[85vw] border-r-2",
};

function DialogContent({ className, children, variant = "center", ...props }: DialogContentProps) {
  const open = useContext(DialogOpenContext);
  // Most dialogs here are opened from a menu, not a DialogTrigger, so Radix has nowhere to return to.
  const opener = useRef<Element | null>(null);
  const { hidden, shown } = VARIANT_MOTION[variant];
  const enter = { duration: duration.base, ease: easing.enter };
  const leave = { duration: duration.fast, ease: easing.exit };

  return (
    // `propagate`: a dialog its parent removes still animates out.
    <AnimatePresence propagate>
      {open && (
        <DialogPrimitive.Portal key="dialog" forceMount>
          <DialogPrimitive.Overlay asChild forceMount>
            <m.div
              className="fixed inset-0 z-40 bg-black/70"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1, transition: enter }}
              exit={{ opacity: 0, transition: leave }}
            />
          </DialogPrimitive.Overlay>
          <DialogPrimitive.Content
            asChild
            forceMount
            {...props}
            onOpenAutoFocus={() => {
              opener.current = document.activeElement;
            }}
            onCloseAutoFocus={(event) => {
              const target = opener.current;
              if (!(target instanceof HTMLElement) || !target.isConnected) return;
              event.preventDefault();
              target.focus();
            }}
          >
            <m.div
              data-slot="dialog-content"
              className={cn(
                "fixed z-50 flex flex-col gap-4 border-foreground bg-card text-card-foreground outline-none",
                VARIANT_CLASSES[variant],
                className,
              )}
              initial={hidden}
              animate={{ ...shown, transition: enter }}
              exit={{ ...hidden, transition: leave }}
            >
              {children}
              {variant === "center" && (
                <DialogPrimitive.Close
                  aria-label="Close"
                  title="Close"
                  className="absolute top-3 right-3 p-1 hover:bg-foreground hover:text-background"
                >
                  <X aria-hidden="true" className="size-4" />
                </DialogPrimitive.Close>
              )}
            </m.div>
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      )}
    </AnimatePresence>
  );
}

function DialogTitle({
  className,
  children,
  ...props
}: ComponentProps<typeof DialogPrimitive.Title>) {
  return (
    <DialogPrimitive.Title
      className={cn("pr-8 text-xl leading-tight font-bold tracking-tight uppercase", className)}
      {...props}
    >
      {children}
    </DialogPrimitive.Title>
  );
}

function DialogDescription({
  className,
  ...props
}: ComponentProps<typeof DialogPrimitive.Description>) {
  return (
    <DialogPrimitive.Description
      className={cn("text-sm text-muted-foreground", className)}
      {...props}
    />
  );
}

function DialogFooter({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex flex-wrap justify-end gap-3 pt-2", className)} {...props} />;
}

export {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
  DialogTrigger,
};
