import { Badge } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format/dateTime";

import { useSignedInUser } from "../session/SessionContext";

export function ProfileDetails() {
  const user = useSignedInUser();
  const rows: [string, string][] = [
    ["Email", user.email],
    ["Status", user.is_active ? "Active" : "Disabled"],
    ["Member since", formatDateTime(user.created_at)],
    ["Last sign-in", formatDateTime(user.last_login_at)],
  ];

  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-[max-content_1fr] items-center gap-x-6 gap-y-3 text-sm">
        {rows.slice(0, 1).map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-xs font-bold tracking-widest uppercase">{label}</dt>
            <dd className="break-all">{value}</dd>
          </div>
        ))}
        <dt className="text-xs font-bold tracking-widest uppercase">Role</dt>
        <dd>
          <Badge variant={user.role === "admin" ? "solid" : "outline"}>{user.role}</Badge>
        </dd>
        {rows.slice(1).map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-xs font-bold tracking-widest uppercase">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted-foreground">
        To change your email or role, ask an administrator.
      </p>
    </div>
  );
}
