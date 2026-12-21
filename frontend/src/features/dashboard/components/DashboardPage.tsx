import * as m from "motion/react-m";

import { useSignedInUser } from "@/features/auth/session/SessionContext";
import { duration, easing } from "@/lib/motion";

import { AccountCard } from "./AccountCard";
import { ServiceCard } from "./ServiceCard";
import { WorkspaceStrip } from "./WorkspaceStrip";

const STAGGER_SECONDS = 0.06;

function Entrance({ index, children }: { index: number; children: React.ReactNode }) {
  return (
    <m.div
      className="h-full"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: duration.base, ease: easing.enter, delay: index * STAGGER_SECONDS }}
    >
      {children}
    </m.div>
  );
}

export function DashboardPage() {
  const user = useSignedInUser();
  const name = user.email.split("@")[0] ?? user.email;

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <p className="text-xl font-bold">Welcome back, {name}</p>
        <p className="text-sm text-muted-foreground">
          Here is your account and the state of the service.
        </p>
      </div>
      <div className="grid items-stretch gap-6 lg:grid-cols-2">
        <Entrance index={0}>
          <AccountCard />
        </Entrance>
        <Entrance index={1}>
          <ServiceCard />
        </Entrance>
      </div>
      <Entrance index={2}>
        <WorkspaceStrip />
      </Entrance>
    </div>
  );
}
