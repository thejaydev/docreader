import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createUser,
  listNewestUsers,
  listUsers,
  resetUserPassword,
  unlockUser,
  updateUser,
} from "../api";
import type { UserChanges } from "../api";
import { USERS_PAGE_SIZE } from "../schemas";

const USERS_KEY = ["users"] as const;

export function useUsers(page: number) {
  const offset = (page - 1) * USERS_PAGE_SIZE;
  return useQuery({
    queryKey: [...USERS_KEY, "list", { page, pageSize: USERS_PAGE_SIZE }],
    queryFn: ({ signal }) => listUsers(USERS_PAGE_SIZE, offset, signal),
  });
}

const RECENT_LIMIT = 10;

export function useRecentUsers() {
  return useQuery({
    // Under the users key, so editing an account refreshes it.
    queryKey: [...USERS_KEY, "recent"],
    queryFn: ({ signal }) => listNewestUsers(RECENT_LIMIT, signal),
  });
}

function useRefreshUsers() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: USERS_KEY });
}

export function useCreateUser() {
  const refresh = useRefreshUsers();
  return useMutation({ mutationFn: createUser, onSuccess: refresh });
}

export function useUpdateUser() {
  const refresh = useRefreshUsers();
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: UserChanges }) => updateUser(id, changes),
    onSuccess: refresh,
  });
}

export function useResetUserPassword() {
  return useMutation({
    mutationFn: (input: { id: string; newPassword: string; mustChangePassword: boolean }) =>
      resetUserPassword(input.id, input.newPassword, input.mustChangePassword),
  });
}

export function useUnlockUser() {
  const refresh = useRefreshUsers();
  return useMutation({ mutationFn: unlockUser, onSuccess: refresh });
}
