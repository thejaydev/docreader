import { createContext, useContext, useSyncExternalStore } from "react";

import type { User } from "../schemas";
import type { SessionManager, SessionState } from "./SessionManager";

export const SessionContext = createContext<SessionManager | null>(null);

export function useSessionManager(): SessionManager {
  const manager = useContext(SessionContext);
  if (manager === null) throw new Error("useSessionManager must be used inside a SessionProvider.");
  return manager;
}

export function useSessionState(): SessionState {
  const manager = useSessionManager();
  return useSyncExternalStore(manager.subscribe, manager.getState);
}

export function useSignedInUser(): User {
  const state = useSessionState();
  if (state.status !== "signed_in") throw new Error("useSignedInUser needs a signed-in session.");
  return state.user;
}
