import { AgentStep } from "@/lib/types";
import { CheckCircle, Circle, Zap } from "lucide-react";

export function ActionLog({ steps }: { steps: AgentStep[] }) {
  if (!steps.length) return <p className="text-xs text-muted-foreground">No actions yet.</p>;

  return (
    <div className="space-y-1 max-h-48 overflow-y-auto scrollbar-thin">
      {steps.map((step) => (
        <div key={step.id} className="flex items-start gap-2 text-xs">
          <CheckCircle className="w-3.5 h-3.5 text-green-500 mt-0.5 shrink-0" />
          <div>
            <span className="font-mono text-muted-foreground">[{step.iteration}]</span>{" "}
            <span className="font-medium">{step.action?.tool ?? "think"}</span>
            {step.action?.parameters && Object.keys(step.action.parameters).length > 0 && (
              <span className="text-muted-foreground">
                {" "}— {Object.values(step.action.parameters).join(", ").slice(0, 60)}
              </span>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
