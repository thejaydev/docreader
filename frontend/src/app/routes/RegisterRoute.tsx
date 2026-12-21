import { RegisterForm } from "@/features/auth/components/RegisterForm";

import { AuthFeatureRoute } from "./AuthFeatureRoute";

export function RegisterRoute() {
  return (
    <AuthFeatureRoute
      feature="registration_enabled"
      closedTitle="Registration is closed"
      closedMessage="Accounts are created by an administrator. Ask one to set up an account for you."
    >
      <RegisterForm />
    </AuthFeatureRoute>
  );
}
