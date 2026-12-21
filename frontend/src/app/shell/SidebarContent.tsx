import { Activity, FlaskConical, Gauge, House, LogOut, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { NavLink } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Wordmark } from "@/components/ui/Wordmark";
import { SidebarChats } from "@/features/chats";
import { ProjectNav } from "@/features/projects/components/ProjectNav";
import { useSignOut } from "@/features/auth/hooks/useSignOut";
import { useSignedInUser } from "@/features/auth/session/SessionContext";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  Icon: LucideIcon;
}

const DASHBOARD: NavItem = { to: "/", label: "Dashboard", Icon: House };

const ADMIN_ITEMS: NavItem[] = [
  { to: "/admin", label: "Overview", Icon: Gauge },
  { to: "/users", label: "Users", Icon: Users },
  { to: "/evaluation", label: "Evaluation", Icon: FlaskConical },
  { to: "/system", label: "System status", Icon: Activity },
];

interface SidebarContentProps {
  onNavigate?: () => void;
}

function NavItemLink({ to, label, Icon, onNavigate }: NavItem & { onNavigate?: () => void }) {
  return (
    <NavLink
      to={to}
      end
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          "flex min-h-11 items-center gap-3 border-2 px-3 text-sm font-bold tracking-wider uppercase",
          isActive
            ? "border-foreground bg-foreground text-background"
            : "border-transparent hover:border-foreground",
        )
      }
    >
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      {label}
    </NavLink>
  );
}

export function SidebarContent({ onNavigate }: SidebarContentProps) {
  const user = useSignedInUser();
  const signOut = useSignOut();

  return (
    <div className="flex h-full flex-col">
      <div className="p-5">
        <Wordmark />
      </div>
      <nav aria-label="Main" className="min-h-0 flex-1 space-y-2 overflow-y-auto px-3 pb-3">
        {(user.role === "admin" ? ADMIN_ITEMS : [DASHBOARD]).map((item) => (
          <NavItemLink key={item.to} {...item} onNavigate={onNavigate} />
        ))}
        <div className="border-t-2 border-foreground pt-3">
          <ProjectNav
            onNavigate={onNavigate}
            renderNested={(projectId) => (
              <SidebarChats projectId={projectId} onNavigate={onNavigate} />
            )}
          />
        </div>
      </nav>
      <div
        data-testid="sidebar-user"
        className="flex items-center gap-3 border-t-2 border-foreground p-4"
      >
        <div className="min-w-0 flex-1 space-y-1">
          <p className="truncate text-sm" title={user.email}>
            {user.email}
          </p>
          <Badge variant={user.role === "admin" ? "solid" : "outline"}>{user.role}</Badge>
        </div>
        <Button
          variant="secondary"
          size="icon"
          className="shrink-0"
          aria-label="Sign out"
          title="Sign out"
          onClick={() => {
            void signOut();
          }}
        >
          <LogOut aria-hidden="true" />
        </Button>
      </div>
    </div>
  );
}
