import { Menu } from "lucide-react";
import { useState } from "react";
import { Outlet, useMatch, useMatches } from "react-router";

import { HeaderSlotContext } from "@/components/layout/headerSlot";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { ReadinessPill } from "@/features/system/components/ReadinessPill";

import { titleOf } from "../routeHandle";
import { SidebarContent } from "./SidebarContent";

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false);
  const [headerSlot, setHeaderSlot] = useState<HTMLDivElement | null>(null);
  const title = useMatches()
    .map((match) => titleOf(match.handle))
    .findLast((candidate) => candidate !== undefined);

  const onProjectPage = useMatch("/projects/:projectId/*") !== null;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_1fr]">
      <aside className="sticky top-0 hidden h-dvh border-r-2 border-foreground bg-card lg:block">
        <SidebarContent />
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b-2 border-foreground bg-background px-4 py-3">
          <Dialog open={menuOpen} onOpenChange={setMenuOpen}>
            <DialogTrigger asChild>
              <Button
                variant="secondary"
                size="icon"
                className="lg:hidden"
                aria-label="Open menu"
                title="Open menu"
              >
                <Menu aria-hidden="true" />
              </Button>
            </DialogTrigger>
            <DialogContent variant="drawer">
              <DialogTitle className="sr-only">Menu</DialogTitle>
              <DialogDescription className="sr-only">Navigate DocReader</DialogDescription>
              <SidebarContent
                onNavigate={() => {
                  setMenuOpen(false);
                }}
              />
            </DialogContent>
          </Dialog>
          {/* A project page carries its own title, a chat puts its title here. */}
          {onProjectPage ? (
            <div ref={setHeaderSlot} className="min-w-0 flex-1" />
          ) : (
            <h1 className="min-w-0 truncate text-lg font-bold tracking-tight uppercase md:text-xl">
              {title}
            </h1>
          )}
          <div className="ml-auto flex shrink-0 items-center gap-3">
            <ReadinessPill />
          </div>
        </header>
        <main className="p-4 md:p-8">
          <HeaderSlotContext value={headerSlot}>
            <Outlet />
          </HeaderSlotContext>
        </main>
      </div>
    </div>
  );
}
