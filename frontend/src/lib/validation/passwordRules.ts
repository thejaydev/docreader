import { z } from "zod";

export const MIN_PASSWORD_LENGTH = 12;
export const MAX_PASSWORD_LENGTH = 128;

export function characterCount(value: string): number {
  return Array.from(value).length;
}

export interface PasswordCheck {
  id: "length" | "lowercase" | "uppercase" | "number" | "special";
  label: string;
  message: string;
  met: boolean;
}

export function passwordChecks(value: string): PasswordCheck[] {
  const length = characterCount(value);
  const fitsLength = length >= MIN_PASSWORD_LENGTH && length <= MAX_PASSWORD_LENGTH;
  return [
    {
      id: "length",
      label: `${MIN_PASSWORD_LENGTH} to ${MAX_PASSWORD_LENGTH} characters`,
      message:
        length < MIN_PASSWORD_LENGTH
          ? `Use at least ${MIN_PASSWORD_LENGTH} characters.`
          : `Use at most ${MAX_PASSWORD_LENGTH} characters.`,
      met: fitsLength,
    },
    {
      id: "lowercase",
      label: "A lowercase letter",
      message: "Add a lowercase letter.",
      met: /\p{Ll}/u.test(value),
    },
    {
      id: "uppercase",
      label: "An uppercase letter",
      message: "Add an uppercase letter.",
      met: /\p{Lu}/u.test(value),
    },
    { id: "number", label: "A number", message: "Add a number.", met: /\p{Nd}/u.test(value) },
    {
      id: "special",
      label: "A special character",
      message: "Add a special character, such as ! @ # $ or -.",
      met: /[^\p{L}\p{N}\s]/u.test(value),
    },
  ];
}

export const newPasswordSchema = z.string().superRefine((value, context) => {
  for (const check of passwordChecks(value)) {
    if (!check.met) context.addIssue({ code: "custom", message: check.message });
  }
});
