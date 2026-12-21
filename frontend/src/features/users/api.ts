import { z } from "zod";

import { apiRequest } from "@/lib/api/client";

import { adminUserPageSchema, adminUserSchema } from "./schemas";
import type { UserRole } from "./schemas";

function userPath(id: string): string {
  return `/users/${encodeURIComponent(id)}`;
}

export function listUsers(limit: number, offset: number, signal: AbortSignal) {
  return apiRequest(`/users?limit=${limit}&offset=${offset}`, adminUserPageSchema, { signal });
}

export function listNewestUsers(limit: number, signal: AbortSignal) {
  return apiRequest(`/users?limit=${limit}&offset=0&order=newest`, adminUserPageSchema, { signal });
}

export interface NewUser {
  email: string;
  password: string;
  role: UserRole;
  mustChangePassword: boolean;
}

export function createUser(user: NewUser) {
  return apiRequest("/users", adminUserSchema, {
    method: "POST",
    body: {
      email: user.email,
      password: user.password,
      role: user.role,
      must_change_password: user.mustChangePassword,
    },
  });
}

export interface UserChanges {
  email?: string;
  role?: UserRole;
  is_active?: boolean;
}

export function updateUser(id: string, changes: UserChanges) {
  return apiRequest(userPath(id), adminUserSchema, { method: "PATCH", body: changes });
}

export function resetUserPassword(id: string, newPassword: string, mustChangePassword: boolean) {
  return apiRequest(`${userPath(id)}/reset-password`, z.undefined(), {
    method: "POST",
    body: { new_password: newPassword, must_change_password: mustChangePassword },
  });
}

export function unlockUser(id: string) {
  return apiRequest(`${userPath(id)}/unlock`, z.undefined(), { method: "POST" });
}
