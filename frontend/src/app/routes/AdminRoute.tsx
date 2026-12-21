import { AdminOverview } from "@/features/admin/components/AdminOverview";
import { AccountCard } from "@/features/dashboard/components/AccountCard";
import { RecentUsers } from "@/features/users/components/RecentUsers";

export function AdminRoute() {
  return (
    <div className="space-y-8">
      <AdminOverview />
      <RecentUsers />
      {/* Administrators have no dashboard, so their password and account actions live here. */}
      <AccountCard />
    </div>
  );
}
