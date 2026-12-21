import { z } from "zod";

export const userSchema = z.object({
  id: z.uuid(),
  email: z.string(),
  role: z.enum(["admin", "user"]),
  is_active: z.boolean(),
  must_change_password: z.boolean(),
  created_at: z.string(),
  last_login_at: z.string().nullable(),
});

export const tokenResponseSchema = z.object({
  access_token: z.string().min(1),
  token_type: z.literal("bearer"),
  expires_in: z.number().positive(),
  user: userSchema,
});

export const authOptionsSchema = z.object({
  registration_enabled: z.boolean(),
  password_reset_enabled: z.boolean(),
});

export const registrationStartedSchema = z.object({
  expires_in_seconds: z.number().int().positive(),
  resend_after_seconds: z.number().int().positive(),
});

export type RegistrationStarted = z.infer<typeof registrationStartedSchema>;
export type AuthOptions = z.infer<typeof authOptionsSchema>;
export type User = z.infer<typeof userSchema>;
export type TokenResponse = z.infer<typeof tokenResponseSchema>;
