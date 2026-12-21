import { ForgotPasswordForm } from "@/features/auth/components/ForgotPasswordForm";

import { AuthFeatureRoute } from "./AuthFeatureRoute";

export function ForgotPasswordRoute() {
  return (
    <AuthFeatureRoute
      feature="password_reset_enabled"
      closedTitle="Reset by email isn't set up"
      closedMessage="Ask an administrator to reset your password."
    >
      <ForgotPasswordForm />
    </AuthFeatureRoute>
  );
}
