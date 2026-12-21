import { createContext, useContext } from "react";

export type ToastKind = "error" | "warning" | "success" | "info";

export interface ToastAction {
  label: string;
  onSelect: () => void;
}

export interface ToastInput {
  id?: string;
  kind: ToastKind;
  message: string;
  reference?: string;
  action?: ToastAction;
  sticky?: boolean;
}

export interface ToastApi {
  show(input: ToastInput): string;
  dismiss(id: string): void;
}

export const ToastContext = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (api === null) throw new Error("useToast must be used inside a ToastProvider.");
  return api;
}
