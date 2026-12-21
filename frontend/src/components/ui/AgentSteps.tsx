import { ChevronDown, ChevronRight } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { describeStep } from "@/lib/steps";
import type { AgentStep } from "@/lib/steps";

export function StepList({ steps, label, id }: { steps: AgentStep[]; label: string; id?: string }) {
  return (
    <ol id={id} aria-label={label} className="list-decimal space-y-1 pl-6 text-sm break-words">
      {steps.map((step) => (
        <li key={step.number}>{describeStep(step)}</li>
      ))}
    </ol>
  );
}

/** The steps, folded away until asked for. */
export function StepsDisclosure({ steps, title }: { steps: AgentStep[]; title: string }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const Icon = open ? ChevronDown : ChevronRight;
  return (
    <div className="space-y-2">
      <Button
        variant="ghost"
        size="sm"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        onClick={() => {
          setOpen(!open);
        }}
      >
        <Icon aria-hidden="true" />
        {title}
      </Button>
      {open && <StepList id={listId} steps={steps} label="Steps taken" />}
    </div>
  );
}
