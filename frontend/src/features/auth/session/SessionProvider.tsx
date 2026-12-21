import { useEffect } from "react";
import type { ReactNode } from "react";

import { setAuthBridge } from "@/lib/api/authBridge";

import { SessionContext } from "./SessionContext";
import type { SessionManager } from "./SessionManager";

interface SessionProviderProps {
  manager: SessionManager;
  children: ReactNode;
}

export function SessionProvider({ manager, children }: SessionProviderProps) {
  useEffect(() => {
    setAuthBridge(manager.bridge());
    void manager.start();
    return () => {
      setAuthBridge(null);
    };
  }, [manager]);

  return <SessionContext.Provider value={manager}>{children}</SessionContext.Provider>;
}
