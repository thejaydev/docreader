import { KeyRound, UserRound } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { ChangePasswordForm } from "@/features/auth/components/ChangePasswordForm";
import { ProfileDetails } from "@/features/auth/components/ProfileDetails";
import { useSignedInUser } from "@/features/auth/session/SessionContext";
import { formatDateTime } from "@/lib/format/dateTime";

export function AccountCard() {
  const user = useSignedInUser();
  const [passwordOpen, setPasswordOpen] = useState(false);
  const rows: [string, string][] = [
    ["Email", user.email],
    ["Member since", formatDateTime(user.created_at)],
    ["Last sign-in", formatDateTime(user.last_login_at)],
  ];

  return (
    <Card role="region" aria-labelledby="dashboard-account-title" className="h-full">
      <CardTitle as="h2" id="dashboard-account-title" className="text-xl">
        Your account
      </CardTitle>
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
      <div className="mt-auto flex flex-wrap gap-3">
        <Dialog>
          <DialogTrigger asChild>
            <Button>
              <UserRound aria-hidden="true" />
              Your account
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogTitle>Your account</DialogTitle>
            <DialogDescription>The details we hold about you.</DialogDescription>
            <ProfileDetails />
          </DialogContent>
        </Dialog>
        <Dialog open={passwordOpen} onOpenChange={setPasswordOpen}>
          <DialogTrigger asChild>
            <Button variant="secondary">
              <KeyRound aria-hidden="true" />
              Change password
            </Button>
          </DialogTrigger>
          <DialogContent>
            <DialogTitle>Change password</DialogTitle>
            <DialogDescription>
              Enter your current password, then choose a new one. Your other devices will be signed
              out.
            </DialogDescription>
            <ChangePasswordForm
              inDialog
              onChanged={() => {
                setPasswordOpen(false);
              }}
            />
          </DialogContent>
        </Dialog>
      </div>
    </Card>
  );
}
