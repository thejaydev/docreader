import { House } from "lucide-react";
import { Link } from "react-router";

import { AuthLayout } from "@/components/layout/AuthLayout";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";

export function NotFoundRoute() {
  return (
    <AuthLayout>
      <Card>
        <CardTitle>Page not found</CardTitle>
        <CardDescription>That address does not exist in DocReader.</CardDescription>
        <Button asChild variant="secondary" className="self-start">
          <Link to="/">
            <House aria-hidden="true" />
            Start page
          </Link>
        </Button>
      </Card>
    </AuthLayout>
  );
}
