import type { TokenResponse, User } from "@/features/auth/schemas";

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: "4b6f0c1e-2d83-4a57-9e0b-7c15a3f6d2e8",
    email: "meera.iyer@vnsgu.ac.in",
    role: "admin",
    is_active: true,
    must_change_password: false,
    created_at: "2026-12-18T09:14:22Z",
    last_login_at: "2026-12-19T08:02:41Z",
    ...overrides,
  };
}

export function makeTokenResponse(
  user: Partial<User> = {},
  accessToken = "access-token-1",
): TokenResponse {
  return { access_token: accessToken, token_type: "bearer", expires_in: 900, user: makeUser(user) };
}

export const INVALID_REFRESH = {
  code: "invalid_refresh_token",
  message: "Your session has ended. Sign in again.",
  trace_id: "f3a1",
};
