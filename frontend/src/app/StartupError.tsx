import { Card, CardDescription, CardTitle } from "@/components/ui/card";

interface StartupErrorProps {
  message: string;
}

export function StartupError({ message }: StartupErrorProps) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md items-center px-4">
      <Card role="alert" className="w-full border-destructive shadow-hard-destructive">
        <CardTitle>DocReader can't start</CardTitle>
        <p className="text-sm">{message}</p>
        <CardDescription>
          Copy .env.example to .env, fill in every variable, then restart the dev server.
        </CardDescription>
      </Card>
    </main>
  );
}
