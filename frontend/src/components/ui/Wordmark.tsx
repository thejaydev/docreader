import { cn } from "@/lib/utils";

export function Wordmark({ className }: { className?: string }) {
  return <span className={cn("text-3xl font-bold tracking-tight", className)}>DocReader</span>;
}
