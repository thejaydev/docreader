import { ArrowLeft, Lock } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { AuthLayout } from "@/components/layout/AuthLayout";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuthOptions } from "@/features/auth/hooks/useAuthOptions";
import type { AuthOptions } from "@/features/auth/schemas";

interface AuthFeatureRouteProps {
  feature: keyof AuthOptions;
  closedTitle: string;
  closedMessage: string;
  children: ReactNode;
}

export function AuthFeatureRoute({
  feature,
  closedTitle,
  closedMessage,
  children,
}: AuthFeatureRouteProps) {
  const options = useAuthOptions();
  const closed = options.isSuccess && !options.data[feature];

  return (
    <AuthLayout>
      {options.isPending && (
        <Card role="status" aria-label="Loading">
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-11 w-full" />
          <Skeleton className="h-11 w-full" />
        </Card>
      )}
      {closed && (
        <Card role="status">
          <Lock aria-hidden="true" className="size-8" />
          <CardTitle>{closedTitle}</CardTitle>
          <CardDescription>{closedMessage}</CardDescription>
          <Button asChild variant="secondary" className="self-start">
            <Link to="/login">
              <ArrowLeft aria-hidden="true" />
              Back to sign in
            </Link>
          </Button>
        </Card>
      )}
      {(options.isError || (options.isSuccess && !closed)) && children}
    </AuthLayout>
  );
}
