import { useEffect } from "react";
import { Navigate, Outlet, useLocation, useSearchParams } from "react-router";

import { useToast } from "@/components/toast/toast";

import { BootScreen } from "@/features/auth/components/BootScreen";
import { BootUnreachable } from "@/features/auth/components/BootUnreachable";
import { loginPathFor, safeNextPath } from "@/features/auth/navigation";
import { useSessionState, useSignedInUser } from "@/features/auth/session/SessionContext";

const FORCED_CHANGE_PATH = "/change-password";

export function SessionGate() {
  const state = useSessionState();
  if (state.status === "restoring") return <BootScreen />;
  if (state.status === "unreachable") return <BootUnreachable />;
  return <Outlet />;
}

export function RequireSignedOut() {
  const state = useSessionState();
  const [params] = useSearchParams();
  if (state.status === "signed_in") {
    return <Navigate to={safeNextPath(params.get("next"))} replace />;
  }
  return <Outlet />;
}

export function RequireSignedIn() {
  const state = useSessionState();
  const location = useLocation();
  if (state.status !== "signed_in") {
    return <Navigate to={loginPathFor(location.pathname, location.search)} replace />;
  }
  const onForcedChangePage = location.pathname === FORCED_CHANGE_PATH;
  if (state.user.must_change_password && !onForcedChangePage) {
    return <Navigate to={FORCED_CHANGE_PATH} replace />;
  }
  if (!state.user.must_change_password && onForcedChangePage) {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

export function RequireAdmin() {
  const user = useSignedInUser();
  const toasts = useToast();
  const allowed = user.role === "admin";

  useEffect(() => {
    if (!allowed) {
      toasts.show({
        id: "no-access",
        kind: "error",
        message: "You don't have access to that page.",
      });
    }
  }, [allowed, toasts]);

  return allowed ? <Outlet /> : <Navigate to="/" replace />;
}
