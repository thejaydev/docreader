import { QueryClientProvider } from "@tanstack/react-query";
import { domAnimation, LazyMotion, MotionConfig } from "motion/react";
import { useState } from "react";
import type { ComponentProps } from "react";
import { RouterProvider } from "react-router";

import { ToastProvider } from "@/components/toast/ToastProvider";
import { SessionManager } from "@/features/auth/session/SessionManager";
import { SessionProvider } from "@/features/auth/session/SessionProvider";
import { createQueryClient } from "@/lib/api/queryClient";

interface AppProps {
  router: ComponentProps<typeof RouterProvider>["router"];
}

export function App({ router }: AppProps) {
  const [queryClient] = useState(createQueryClient);
  const [manager] = useState(
    () =>
      new SessionManager({
        onSignedOut: () => {
          queryClient.clear();
        },
      }),
  );

  return (
    <MotionConfig reducedMotion="user">
      <LazyMotion features={domAnimation}>
        <QueryClientProvider client={queryClient}>
          <ToastProvider>
            <SessionProvider manager={manager}>
              <RouterProvider router={router} />
            </SessionProvider>
          </ToastProvider>
        </QueryClientProvider>
      </LazyMotion>
    </MotionConfig>
  );
}
