import { AuthLayout } from "@/components/layout/AuthLayout";
import { ChangePasswordForm } from "@/features/auth/components/ChangePasswordForm";

export function ChangePasswordRoute() {
  return (
    <AuthLayout>
      <ChangePasswordForm forced />
    </AuthLayout>
  );
}
