import { z } from "zod";

import type { FieldError } from "@/lib/api/errors";
import { newPasswordSchema } from "@/lib/validation/passwordRules";

export const loginFormSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Enter your email.")
    .pipe(z.email("Enter a valid email address.")),
  password: z.string().min(1, "Enter your password."),
});

export const changePasswordFormSchema = z
  .object({
    current: z.string().min(1, "Enter your current password."),
    next: newPasswordSchema,
    confirm: z.string(),
  })
  .superRefine((values, context) => {
    if (values.confirm !== values.next) {
      context.addIssue({ code: "custom", path: ["confirm"], message: "Passwords don't match." });
    }
    if (values.next !== "" && values.next === values.current) {
      context.addIssue({
        code: "custom",
        path: ["next"],
        message: "Choose a password different from the current one.",
      });
    }
  });

export type FieldMessages = Partial<Record<string, string>>;

export function firstMessagePerField(error: z.ZodError): FieldMessages {
  const messages: FieldMessages = {};
  for (const issue of error.issues) {
    messages[String(issue.path[0] ?? "")] ??= issue.message;
  }
  return messages;
}

export function serverFieldMessages(
  fieldErrors: FieldError[],
  fields: Record<string, string>,
): FieldMessages {
  const messages: FieldMessages = {};
  for (const fieldError of fieldErrors) {
    for (const [serverName, formName] of Object.entries(fields)) {
      if (fieldError.field === serverName || fieldError.field.endsWith(`.${serverName}`)) {
        messages[formName] ??= fieldError.message;
      }
    }
  }
  return messages;
}

export const registerFormSchema = z
  .object({
    email: z
      .string()
      .trim()
      .min(1, "Enter your email.")
      .pipe(z.email("Enter a valid email address.")),
    password: newPasswordSchema,
    confirm: z.string(),
  })
  .superRefine((values, context) => {
    if (values.confirm !== values.password) {
      context.addIssue({ code: "custom", path: ["confirm"], message: "Passwords don't match." });
    }
  });

export const forgotPasswordFormSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Enter your email.")
    .pipe(z.email("Enter a valid email address.")),
});

export const resetPasswordFormSchema = z
  .object({ password: newPasswordSchema, confirm: z.string() })
  .superRefine((values, context) => {
    if (values.confirm !== values.password) {
      context.addIssue({ code: "custom", path: ["confirm"], message: "Passwords don't match." });
    }
  });
