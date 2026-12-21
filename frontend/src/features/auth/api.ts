import { z } from "zod";

import { apiRequest } from "@/lib/api/client";

import { authOptionsSchema, registrationStartedSchema, tokenResponseSchema } from "./schemas";

export function loginRequest(email: string, password: string) {
  return apiRequest("/auth/login", tokenResponseSchema, {
    method: "POST",
    body: { email, password },
    auth: false,
  });
}

export function refreshRequest() {
  return apiRequest("/auth/refresh", tokenResponseSchema, { method: "POST", auth: false });
}

export function logoutRequest() {
  return apiRequest("/auth/logout", z.undefined(), { method: "POST", auth: false });
}

export function changePasswordRequest(currentPassword: string, newPassword: string) {
  return apiRequest("/auth/change-password", tokenResponseSchema, {
    method: "POST",
    body: { current_password: currentPassword, new_password: newPassword },
  });
}

export function getAuthOptions(signal: AbortSignal) {
  return apiRequest("/auth/options", authOptionsSchema, { signal, auth: false });
}

export function registerRequest(email: string, password: string) {
  return apiRequest("/auth/register", registrationStartedSchema, {
    method: "POST",
    body: { email, password },
    auth: false,
  });
}

export function resendCodeRequest(email: string) {
  return apiRequest("/auth/register/resend", registrationStartedSchema, {
    method: "POST",
    body: { email },
    auth: false,
  });
}

export function verifyRegistrationRequest(email: string, code: string) {
  return apiRequest("/auth/register/verify", tokenResponseSchema, {
    method: "POST",
    body: { email, code },
    auth: false,
  });
}

export function forgotPasswordRequest(email: string) {
  return apiRequest("/auth/forgot-password", z.undefined(), {
    method: "POST",
    body: { email },
    auth: false,
  });
}

export function resetPasswordRequest(token: string, newPassword: string) {
  return apiRequest("/auth/reset-password", z.undefined(), {
    method: "POST",
    body: { token, new_password: newPassword },
    auth: false,
  });
}
