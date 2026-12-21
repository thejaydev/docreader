import { Link } from "react-router";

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
import { formatDateTime } from "@/lib/format/dateTime";

import { useRecentUsers } from "../hooks/useUsers";
import { UserStatus } from "./UserStatus";

const COLUMNS = ["Email", "Role", "Status", "Joined", "Last sign-in"] as const;
const SKELETON_ROWS = 5;

export function RecentUsers() {
  const users = useRecentUsers();

  return (
    <section aria-labelledby="recent-users-title" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="recent-users-title" className="text-xl font-bold">
          Latest users
        </h2>
        <Button asChild variant="secondary" size="sm">
          <Link to="/users">All users</Link>
        </Button>
      </div>
      {users.isError && !users.data ? (
        <div role="alert" className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-destructive">Couldn&apos;t load the users.</p>
          <Button variant="secondary" size="sm" onClick={() => void users.refetch()}>
            Try again
          </Button>
        </div>
      ) : users.data?.items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No accounts yet.</p>
      ) : (
        <Table aria-busy={users.isPending}>
          <caption className="sr-only">The ten newest accounts</caption>
          <TableHeader>
            <TableRow>
              {COLUMNS.map((column) => (
                <TableHead key={column}>{column}</TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {users.isPending &&
              Array.from({ length: SKELETON_ROWS }, (_, row) => (
                <TableRow key={row}>
                  {COLUMNS.map((column) => (
                    <TableCell key={column}>
                      <Skeleton className="h-5 w-full min-w-16" />
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            {users.data?.items.map((user) => (
              <TableRow key={user.id}>
                <TableCell className="whitespace-nowrap">{user.email}</TableCell>
                <TableCell>
                  <Badge variant={user.role === "admin" ? "solid" : "outline"}>{user.role}</Badge>
                </TableCell>
                <TableCell>
                  <UserStatus user={user} now={users.dataUpdatedAt} />
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {formatDateTime(user.created_at)}
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  {formatDateTime(user.last_login_at)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  );
}
