import type { ReactNode } from "react";

import { Wordmark } from "@/components/ui/Wordmark";

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-md flex-col justify-center px-4 py-8">
      <div className="mb-6 flex justify-center">
        <Wordmark />
      </div>
      {children}
    </main>
  );
}
