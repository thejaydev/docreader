import { createBrowserRouter } from "react-router";
import type { RouteObject } from "react-router";

import type { RouteHandle } from "./routeHandle";
import { AdminRoute } from "./routes/AdminRoute";
import { RequireAdmin, RequireSignedIn, RequireSignedOut, SessionGate } from "./guards";
import { AppShell } from "./shell/AppShell";
import { ChangePasswordRoute } from "./routes/ChangePasswordRoute";
import { ForgotPasswordRoute } from "./routes/ForgotPasswordRoute";
import { DashboardRoute } from "./routes/DashboardRoute";
import { LoginRoute } from "./routes/LoginRoute";
import { NotFoundRoute } from "./routes/NotFoundRoute";
import { ProjectRoute } from "./routes/ProjectRoute";
import { RegisterRoute } from "./routes/RegisterRoute";
import { ResetPasswordRoute } from "./routes/ResetPasswordRoute";
import { SystemRoute } from "./routes/SystemRoute";
import { UsersRoute } from "./routes/UsersRoute";

export const appRoutes: RouteObject[] = [
  {
    element: <SessionGate />,
    children: [
      {
        element: <RequireSignedOut />,
        children: [
          { path: "/login", element: <LoginRoute /> },
          { path: "/register", element: <RegisterRoute /> },
          { path: "/forgot-password", element: <ForgotPasswordRoute /> },
        ],
      },
      { path: "/reset-password", element: <ResetPasswordRoute /> },
      {
        element: <RequireSignedIn />,
        children: [
          { path: "/change-password", element: <ChangePasswordRoute /> },
          {
            element: <AppShell />,
            children: [
              {
                path: "/",
                element: <DashboardRoute />,
                handle: { title: "Dashboard" } satisfies RouteHandle,
              },
              {
                path: "/projects/:projectId",
                element: <ProjectRoute />,
                handle: { title: "Project" } satisfies RouteHandle,
              },
              {
                path: "/projects/:projectId/chats/:chatId",
                // Loaded on first use: it brings the Markdown renderer with it.
                lazy: () =>
                  import("./routes/ChatRoute").then((module) => ({ Component: module.ChatRoute })),
                handle: { title: "Chat" } satisfies RouteHandle,
              },
              {
                element: <RequireAdmin />,
                children: [
                  {
                    path: "/admin",
                    element: <AdminRoute />,
                    handle: { title: "Overview" } satisfies RouteHandle,
                  },
                  {
                    path: "/evaluation",
                    lazy: () =>
                      import("./routes/EvaluationRoute").then((module) => ({
                        Component: module.EvaluationRoute,
                      })),
                    handle: { title: "Evaluation" } satisfies RouteHandle,
                  },
                  {
                    path: "/system",
                    element: <SystemRoute />,
                    handle: { title: "System status" } satisfies RouteHandle,
                  },
                  {
                    path: "/users",
                    element: <UsersRoute />,
                    handle: { title: "Users" } satisfies RouteHandle,
                  },
                ],
              },
            ],
          },
        ],
      },
      { path: "*", element: <NotFoundRoute /> },
    ],
  },
];

export function createBrowserAppRouter() {
  return createBrowserRouter(appRoutes);
}
