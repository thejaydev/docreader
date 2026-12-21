import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { domAnimation, LazyMotion } from "motion/react";
import { http, HttpResponse } from "msw";

import { ToastContext } from "@/components/toast/toast";
import type { ToastApi, ToastInput } from "@/components/toast/toast";
import { SessionContext } from "@/features/auth/session/SessionContext";
import { SessionManager } from "@/features/auth/session/SessionManager";
import { setAuthBridge } from "@/lib/api/authBridge";

import { makeTokenResponse } from "./fixtures";
import { server } from "./server";

export interface RecordedToasts {
  shown: ToastInput[];
  dismissed: string[];
}

export function createTestSession(): SessionManager {
  const manager = new SessionManager({
    onSignedOut: () => undefined,
    wait: () => Promise.resolve(),
  });
  setAuthBridge(manager.bridge());
  return manager;
}

export async function createSignedInSession(
  user: Parameters<typeof makeTokenResponse>[0] = {},
): Promise<SessionManager> {
  server.use(http.post("*/api/v1/auth/login", () => HttpResponse.json(makeTokenResponse(user))));
  const manager = createTestSession();
  await manager.login("meera.iyer@vnsgu.ac.in", "river-bank-lantern-42");
  return manager;
}

export interface AuthOptionsFixture {
  registration_enabled: boolean;
  password_reset_enabled: boolean;
}

export const NO_OPTIONAL_FEATURES: AuthOptionsFixture = {
  registration_enabled: false,
  password_reset_enabled: false,
};

interface RenderOptions {
  manager?: SessionManager;
  path?: string;
  authOptions?: AuthOptionsFixture;
}

export function renderWithProviders(ui: ReactElement, options: RenderOptions = {}) {
  server.use(
    http.get("*/api/v1/auth/options", () =>
      HttpResponse.json(options.authOptions ?? NO_OPTIONAL_FEATURES),
    ),
  );
  const manager = options.manager ?? createTestSession();
  const toasts: RecordedToasts = { shown: [], dismissed: [] };
  const toastApi: ToastApi = {
    show(input) {
      toasts.shown.push(input);
      return input.id ?? `toast-${toasts.shown.length}`;
    },
    dismiss(id) {
      toasts.dismissed.push(id);
    },
  };
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={queryClient}>
      <SessionContext.Provider value={manager}>
        <ToastContext.Provider value={toastApi}>
          <LazyMotion features={domAnimation} strict>
            <MemoryRouter initialEntries={[options.path ?? "/"]}>{ui}</MemoryRouter>
          </LazyMotion>
        </ToastContext.Provider>
      </SessionContext.Provider>
    </QueryClientProvider>,
  );
  return { ...result, manager, toasts, queryClient };
}
