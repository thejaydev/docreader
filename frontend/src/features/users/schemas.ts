import { z } from "zod";

import { userSchema } from "@/features/auth/schemas";

export const adminUserSchema = userSchema.extend({
  failed_login_count: z.number(),
  locked_until: z.string().nullable(),
  password_changed_at: z.string(),
});

export const adminUserPageSchema = z.object({
  items: z.array(adminUserSchema),
  total: z.number().int().min(0),
  limit: z.number().int().min(1),
  offset: z.number().int().min(0),
});

export type AdminUser = z.infer<typeof adminUserSchema>;
export type UserRole = AdminUser["role"];
export const USERS_PAGE_SIZE = 20;
