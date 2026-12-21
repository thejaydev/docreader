import { Check, Circle } from "lucide-react";

import { passwordChecks } from "@/lib/validation/passwordRules";
import { cn } from "@/lib/utils";

export function PasswordChecklist({ value, className }: { value: string; className?: string }) {
  return (
    <ul aria-label="Password requirements" className={cn("space-y-1 text-xs", className)}>
      {passwordChecks(value).map((check) => (
        <li
          key={check.id}
          className={cn(
            "flex items-center gap-1.5",
            check.met ? "font-bold text-foreground" : "text-muted-foreground",
          )}
        >
          {check.met ? (
            <Check aria-hidden="true" className="size-3.5 shrink-0" />
          ) : (
            <Circle aria-hidden="true" className="size-3.5 shrink-0" />
          )}
          {check.label}
          <span className="sr-only">{check.met ? " (done)" : " (not done yet)"}</span>
        </li>
      ))}
    </ul>
  );
}
