import { z } from "zod";

import { newPasswordSchema } from "@/lib/validation/passwordRules";

const emailSchema = z
  .string()
  .trim()
  .min(1, "Enter an email address.")
  .pipe(z.email("Enter a valid email address."));

const roleSchema = z.enum(["admin", "user"]);

export const createUserFormSchema = z.object({
  email: emailSchema,
  password: newPasswordSchema,
  role: roleSchema,
  mustChangePassword: z.boolean(),
});

export const editUserFormSchema = z.object({ email: emailSchema, role: roleSchema });

export const resetPasswordFormSchema = z.object({
  password: newPasswordSchema,
  mustChangePassword: z.boolean(),
});
