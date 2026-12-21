import { ArrowRight, CircleCheck, CircleX, Info, TriangleAlert, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { AnimatePresence } from "motion/react";
import * as m from "motion/react-m";
import { useCallback, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import { Toast as RadixToast } from "radix-ui";

import { duration, easing } from "@/lib/motion";
import { cn } from "@/lib/utils";

import { ToastContext } from "./toast";
import type { ToastApi, ToastInput, ToastKind } from "./toast";

const MAX_VISIBLE = 3;
const AUTO_DISMISS_MS: Record<ToastKind, number> = {
  success: 5000,
  info: 5000,
  warning: 8000,
  error: 8000,
};

const KIND_STYLES: Record<ToastKind, { box: string; Icon: LucideIcon }> = {
  error: { box: "border-foreground bg-destructive text-destructive-foreground", Icon: CircleX },
  warning: {
    box: "border-dashed border-foreground bg-background text-foreground",
    Icon: TriangleAlert,
  },
  success: { box: "border-foreground bg-foreground text-background", Icon: CircleCheck },
  info: { box: "border-foreground bg-card text-card-foreground", Icon: Info },
};

interface ActiveToast extends ToastInput {
  id: string;
  nonce: number;
}

interface ToastItemProps {
  toast: ActiveToast;
  onClose: () => void;
}

function ToastItem({ toast, onClose }: ToastItemProps) {
  const { box, Icon } = KIND_STYLES[toast.kind];
  const stays = toast.sticky === true || toast.action !== undefined;
  return (
    <RadixToast.Root
      asChild
      forceMount
      open
      type={toast.kind === "error" || toast.kind === "warning" ? "foreground" : "background"}
      duration={stays ? Infinity : AUTO_DISMISS_MS[toast.kind]}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <m.li
        initial={{ opacity: 0, x: 24 }}
        animate={{ opacity: 1, x: 0 }}
        exit={{ opacity: 0, x: 24, transition: { duration: duration.fast, ease: easing.exit } }}
        transition={{ duration: duration.base, ease: easing.enter }}
        className={cn("flex items-start gap-3 border-2 p-3 text-sm shadow-hard", box)}
      >
        <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <div className="min-w-0 flex-1">
          <RadixToast.Description>{toast.message}</RadixToast.Description>
          {toast.reference !== undefined && (
            <p className="mt-1 text-xs opacity-80">Ref: {toast.reference}</p>
          )}
          {toast.action !== undefined && (
            <RadixToast.Action
              altText={toast.action.label}
              onClick={toast.action.onSelect}
              className="mt-2 font-bold uppercase underline decoration-2 underline-offset-4 hover:bg-foreground hover:text-background"
            >
              <span className="inline-flex items-center gap-1.5">
                {toast.action.label}
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </span>
            </RadixToast.Action>
          )}
        </div>
        <RadixToast.Close
          aria-label="Dismiss"
          className="-m-1 p-1 hover:bg-foreground hover:text-background"
        >
          <X aria-hidden="true" className="size-4" />
        </RadixToast.Close>
      </m.li>
    </RadixToast.Root>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ActiveToast[]>([]);
  const counter = useRef(0);

  const show = useCallback((input: ToastInput): string => {
    counter.current += 1;
    const next: ActiveToast = {
      ...input,
      id: input.id ?? `toast-${counter.current}`,
      nonce: counter.current,
    };
    setToasts((current) => {
      const replaced = current.some((toast) => toast.id === next.id);
      const updated = replaced
        ? current.map((toast) => (toast.id === next.id ? next : toast))
        : [...current, next];
      return updated.slice(-MAX_VISIBLE);
    });
    return next.id;
  }, []);

  const dismiss = useCallback((id: string) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const api = useMemo<ToastApi>(() => ({ show, dismiss }), [show, dismiss]);

  return (
    <ToastContext.Provider value={api}>
      <RadixToast.Provider label="Notifications" swipeDirection="right">
        {children}
        <AnimatePresence>
          {toasts.map((toast) => (
            <ToastItem
              key={`${toast.id}:${toast.nonce}`}
              toast={toast}
              onClose={() => {
                dismiss(toast.id);
              }}
            />
          ))}
        </AnimatePresence>
        <RadixToast.Viewport
          hotkey={["F8"]}
          className="fixed inset-x-3 top-3 z-50 m-0 flex list-none flex-col gap-2 p-0 outline-none sm:inset-x-auto sm:right-4 sm:top-4 sm:w-96"
        />
      </RadixToast.Provider>
    </ToastContext.Provider>
  );
}
