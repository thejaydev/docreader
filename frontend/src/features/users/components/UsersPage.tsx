import { AnimatePresence } from "motion/react";
import {
  ChevronLeft,
  ChevronRight,
  LockOpen,
  Pencil,
  RefreshCw,
  UserCheck,
  UserPlus,
  UserX,
  KeyRound,
} from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { useToast } from "@/components/toast/toast";
import { useErrorToast } from "@/components/toast/useErrorToast";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useSignedInUser } from "@/features/auth/session/SessionContext";
import { formatDateTime } from "@/lib/format/dateTime";

import { reportUserFailure } from "../errors";
import { useUnlockUser, useUpdateUser, useUsers } from "../hooks/useUsers";
import type { AdminUser } from "../schemas";
import { CreateUserDialog } from "./CreateUserDialog";
import { DeactivateUserDialog } from "./DeactivateUserDialog";
import { EditUserDialog } from "./EditUserDialog";
import { ResetPasswordDialog } from "./ResetPasswordDialog";
import { isLocked, UserStatus } from "./UserStatus";

type OpenDialog =
  | { kind: "create" }
  | { kind: "edit"; user: AdminUser }
  | { kind: "reset"; user: AdminUser }
  | { kind: "deactivate"; user: AdminUser };

const SKELETON_ROWS = 5;

function parsePage(value: string | null): number {
  const page = Number.parseInt(value ?? "", 10);
  return Number.isInteger(page) && page >= 1 ? page : 1;
}

export function UsersPage() {
  const me = useSignedInUser();
  const toasts = useToast();
  const [params, setParams] = useSearchParams();
  const page = parsePage(params.get("page"));
  const users = useUsers(page);
  const update = useUpdateUser();
  const unlock = useUnlockUser();
  const [dialog, setDialog] = useState<OpenDialog | null>(null);
  useErrorToast(users.error, "users-load-error");
  const busy = update.isPending || unlock.isPending;
  const now = users.dataUpdatedAt;

  function goToPage(next: number) {
    setParams(next === 1 ? {} : { page: String(next) });
  }

  async function activate(user: AdminUser) {
    try {
      await update.mutateAsync({ id: user.id, changes: { is_active: true } });
      toasts.show({
        id: "user-activated",
        kind: "success",
        message: `${user.email} was activated.`,
      });
    } catch (error) {
      reportUserFailure(error, toasts);
    }
  }

  async function unlockAccount(user: AdminUser) {
    try {
      await unlock.mutateAsync(user.id);
      toasts.show({ id: "user-unlocked", kind: "success", message: `${user.email} was unlocked.` });
    } catch (error) {
      reportUserFailure(error, toasts);
    }
  }

  const data = users.data;
  const from = data ? data.offset + 1 : 0;
  const to = data ? data.offset + data.items.length : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-end gap-4">
        <Button
          onClick={() => {
            setDialog({ kind: "create" });
          }}
        >
          <UserPlus aria-hidden="true" />
          New user
        </Button>
      </div>

      {users.isError && !users.isFetching && (
        <div className="flex flex-wrap items-center gap-4 border-2 border-destructive p-4">
          <p className="text-sm font-bold text-destructive">Couldn't load the accounts.</p>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Try loading again"
            title="Try loading again"
            onClick={() => {
              void users.refetch();
            }}
          >
            <RefreshCw aria-hidden="true" />
          </Button>
        </div>
      )}

      {(users.isPending || data) && (
        <Table aria-busy={users.isPending}>
          <caption className="sr-only">Accounts</caption>
          <TableHeader>
            <TableRow>
              <TableHead>Email</TableHead>
              <TableHead>Role</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Last sign-in</TableHead>
              <TableHead>
                <span className="sr-only">Actions</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {users.isPending &&
              Array.from({ length: SKELETON_ROWS }, (_, index) => (
                <TableRow key={index}>
                  {Array.from({ length: 5 }, (_cell, cell) => (
                    <TableCell key={cell}>
                      <Skeleton className="h-5 w-full min-w-16" />
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            {data?.items.map((user) => (
              <TableRow key={user.id}>
                <TableCell className="whitespace-nowrap">{user.email}</TableCell>
                <TableCell>
                  <Badge variant={user.role === "admin" ? "solid" : "outline"}>{user.role}</Badge>
                </TableCell>
                <TableCell>
                  <UserStatus user={user} now={now} />
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {formatDateTime(user.last_login_at)}
                </TableCell>
                <TableCell>
                  {user.id === me.id ? (
                    <div className="flex justify-end">
                      <Badge variant="outline">You</Badge>
                    </div>
                  ) : (
                    <div className="flex justify-end gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Edit ${user.email}`}
                        title="Edit"
                        onClick={() => {
                          setDialog({ kind: "edit", user });
                        }}
                      >
                        <Pencil aria-hidden="true" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        aria-label={`Reset password for ${user.email}`}
                        title="Reset password"
                        onClick={() => {
                          setDialog({ kind: "reset", user });
                        }}
                      >
                        <KeyRound aria-hidden="true" />
                      </Button>
                      {isLocked(user, now) && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Unlock ${user.email}`}
                          title="Unlock"
                          disabled={busy}
                          onClick={() => {
                            void unlockAccount(user);
                          }}
                        >
                          <LockOpen aria-hidden="true" />
                        </Button>
                      )}
                      {user.is_active ? (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Deactivate ${user.email}`}
                          title="Deactivate"
                          onClick={() => {
                            setDialog({ kind: "deactivate", user });
                          }}
                        >
                          <UserX aria-hidden="true" />
                        </Button>
                      ) : (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Activate ${user.email}`}
                          title="Activate"
                          disabled={busy}
                          onClick={() => {
                            void activate(user);
                          }}
                        >
                          <UserCheck aria-hidden="true" />
                        </Button>
                      )}
                    </div>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      {data?.items.length === 0 && (
        <p className="text-sm text-muted-foreground">There are no accounts on this page.</p>
      )}

      {data && (
        <nav aria-label="Pagination" className="flex items-center justify-between gap-4">
          <p className="text-sm text-muted-foreground">
            {data.items.length === 0 ? "0" : `${from}–${to}`} of {data.total}
          </p>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="icon"
              aria-label="Previous page"
              title="Previous page"
              disabled={page === 1}
              onClick={() => {
                goToPage(page - 1);
              }}
            >
              <ChevronLeft aria-hidden="true" />
            </Button>
            <Button
              variant="secondary"
              size="icon"
              aria-label="Next page"
              title="Next page"
              disabled={data.offset + data.items.length >= data.total}
              onClick={() => {
                goToPage(page + 1);
              }}
            >
              <ChevronRight aria-hidden="true" />
            </Button>
          </div>
        </nav>
      )}

      <AnimatePresence>
        {dialog?.kind === "create" && (
          <CreateUserDialog
            key="create"
            onClose={() => {
              setDialog(null);
            }}
          />
        )}
        {dialog?.kind === "edit" && (
          <EditUserDialog
            key="edit"
            user={dialog.user}
            onClose={() => {
              setDialog(null);
            }}
          />
        )}
        {dialog?.kind === "reset" && (
          <ResetPasswordDialog
            key="reset"
            user={dialog.user}
            onClose={() => {
              setDialog(null);
            }}
          />
        )}
        {dialog?.kind === "deactivate" && (
          <DeactivateUserDialog
            key="deactivate"
            user={dialog.user}
            onClose={() => {
              setDialog(null);
            }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
