import { Check, Eye, EyeOff, X } from "lucide-react";
import { useId, useState } from "react";
import type { ComponentPropsWithRef, ReactNode } from "react";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

export interface TextFieldProps extends Omit<
  ComponentPropsWithRef<"input">,
  "id" | "aria-invalid" | "aria-describedby"
> {
  label: string;
  error?: string;
  helper?: string;
  helperPassed?: boolean;
  invalid?: boolean;
  trailing?: ReactNode;
}

export function TextField({
  label,
  error,
  helper,
  helperPassed = false,
  invalid = false,
  trailing,
  className,
  ...rest
}: TextFieldProps) {
  const id = useId();
  const messageId = `${id}-message`;
  const hasMessage = error !== undefined || helper !== undefined;
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <div className="relative">
        <Input
          id={id}
          aria-invalid={error !== undefined || invalid}
          aria-describedby={hasMessage ? messageId : undefined}
          className={cn(trailing !== undefined && "pr-16", className)}
          {...rest}
        />
        {trailing !== undefined && (
          <div className="absolute inset-y-0 right-2 flex items-center">{trailing}</div>
        )}
      </div>
      {error !== undefined && (
        <p id={messageId} className="flex items-center gap-1.5 text-xs font-bold text-destructive">
          <X aria-hidden="true" className="size-3.5 shrink-0" />
          {error}
        </p>
      )}
      {error === undefined && helper !== undefined && (
        <p
          id={messageId}
          className={cn(
            "flex items-center gap-1.5 text-xs",
            helperPassed ? "font-bold text-foreground" : "text-muted-foreground",
          )}
        >
          {helperPassed && <Check aria-hidden="true" className="size-3.5 shrink-0" />}
          {helper}
        </p>
      )}
    </div>
  );
}

export function PasswordField(props: Omit<TextFieldProps, "type" | "trailing">) {
  const [visible, setVisible] = useState(false);
  return (
    <TextField
      {...props}
      type={visible ? "text" : "password"}
      trailing={
        <button
          type="button"
          aria-label="Show password"
          aria-pressed={visible}
          onClick={() => {
            setVisible((current) => !current);
          }}
          title="Show password"
          className="p-1.5 hover:bg-foreground hover:text-background"
        >
          {visible ? (
            <EyeOff aria-hidden="true" className="size-4" />
          ) : (
            <Eye aria-hidden="true" className="size-4" />
          )}
        </button>
      }
    />
  );
}
