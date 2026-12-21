import { KeyRound, Lock, UserCheck, UserX } from "lucide-react";

import { Badge } from "@/components/ui/badge";

import type { AdminUser } from "../schemas";

interface UserStatusProps {
  user: AdminUser;
  now: number;
}

export function isLocked(user: AdminUser, now: number): boolean {
  return user.locked_until !== null && new Date(user.locked_until).getTime() > now;
}

export function UserStatus({ user, now }: UserStatusProps) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {user.is_active ? (
        <Badge variant="solid">
          <UserCheck aria-hidden="true" />
          Active
        </Badge>
      ) : (
        <Badge variant="destructive">
          <UserX aria-hidden="true" />
          Disabled
        </Badge>
      )}
      {isLocked(user, now) && (
        <Badge variant="dashed">
          <Lock aria-hidden="true" />
          Locked
        </Badge>
      )}
      {user.must_change_password && (
        <Badge variant="outline">
          <KeyRound aria-hidden="true" />
          Must change password
        </Badge>
      )}
    </div>
  );
}
