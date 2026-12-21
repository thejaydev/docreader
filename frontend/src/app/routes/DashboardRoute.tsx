import { Navigate } from "react-router";

import { useSignedInUser } from "@/features/auth/session/SessionContext";
import { DashboardPage } from "@/features/dashboard/components/DashboardPage";

export function DashboardRoute() {
  const user = useSignedInUser();
  return user.role === "admin" ? <Navigate to="/admin" replace /> : <DashboardPage />;
}
