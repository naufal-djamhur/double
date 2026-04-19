"use client";
import { useState } from "react";
import { AgentStep } from "@/lib/types";
import { ChevronDown, ChevronRight, Copy, Check, Brain, Zap, Eye } from "lucide-react";
import { fmtTimeWithSeconds } from "@/lib/tz";

function useCopy(text: string) {
  const [copied, setCopied] = useState(false);
  const copy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return { copied, copy };
}

function StepCard({ step, isLast }: { step: AgentStep; isLast: boolean }) {
  const [open, setOpen] = useState(isLast); // auto-open latest step
  const copyText = JSON.stringify({ thought: step.thought, action: step.action, observation: step.observation }, null, 2);
  const { copied, copy } = useCopy(copyText);

  const toolName = step.action?.tool ?? "think";

  return (
    <div className={`border border-border rounded-lg overflow-hidden ${isLast ? "border-primary/30" : ""}`}>
      {/* Step header — outer div handles expand, inner div handles copy */}
      <div
        role="button"
        tabIndex={0}
        className="w-full flex items-center gap-2 px-3 py-2 bg-card hover:bg-accent transition-colors text-left cursor-pointer"
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => e.key === "Enter" && setOpen((o) => !o)}
      >
        {open ? <ChevronDown className="w-3 h-3 shrink-0" /> : <ChevronRight className="w-3 h-3 shrink-0" />}

        <span className="text-[10px] font-mono text-muted-foreground shrink-0">
          #{step.iteration}
        </span>

        <span className="text-xs font-medium flex-1 truncate text-left">
          {toolName}
          {step.action?.parameters && Object.values(step.action.parameters).length > 0 && (
            <span className="text-muted-foreground font-normal">
              {" "}— {String(Object.values(step.action.parameters)[0] ?? "").slice(0, 50)}
            </span>
          )}
        </span>

        <span className="text-[10px] text-muted-foreground shrink-0">
          {fmtTimeWithSeconds(step.created_at)}
        </span>

        <div
          role="button"
          tabIndex={0}
          onClick={copy}
          onKeyDown={(e) => e.key === "Enter" && copy(e as any)}
          className="p-0.5 rounded hover:bg-muted shrink-0 cursor-pointer"
        >
          {copied ? <Check className="w-3 h-3 text-green-500" /> : <Copy className="w-3 h-3 text-muted-foreground" />}
        </div>
      </div>

      {/* Step detail */}
      {open && (
        <div className="border-t border-border divide-y divide-border/50">
          {step.thought && (
            <div className="px-3 py-2 flex gap-2">
              <Brain className="w-3 h-3 text-purple-500 shrink-0 mt-0.5" />
              <div>
                <p className="text-[10px] font-semibold text-purple-500 mb-0.5">Thought</p>
                <p className="text-xs text-muted-foreground leading-relaxed">{step.thought}</p>
              </div>
            </div>
          )}

          {step.action && (
            <div className="px-3 py-2 flex gap-2">
              <Zap className="w-3 h-3 text-blue-500 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <p className="text-[10px] font-semibold text-blue-500 mb-0.5">Action · {step.action.tool}</p>
                <pre className="text-[10px] bg-muted px-2 py-1.5 rounded font-mono overflow-x-auto leading-relaxed">
                  {JSON.stringify(step.action.parameters, null, 2)}
                </pre>
              </div>
            </div>
          )}

          {step.observation && (
            <div className="px-3 py-2 flex gap-2">
              <Eye className="w-3 h-3 text-green-500 shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <p className="text-[10px] font-semibold text-green-500 mb-0.5">Observation</p>
                <p className="text-[10px] text-muted-foreground font-mono break-all leading-relaxed">
                  {step.observation.slice(0, 400)}
                  {step.observation.length > 400 && "…"}
                </p>
              </div>
            </div>
          )}

          {step.screenshot && (
            <div className="px-3 py-2">
              <img
                src={`data:image/jpeg;base64,${step.screenshot}`}
                className="h-20 rounded border border-border object-cover"
                alt="Step screenshot"
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function ReActViewer({ steps }: { steps: AgentStep[] }) {
  if (!steps.length) return (
    <p className="text-xs text-muted-foreground py-4 text-center">
      No ReAct steps yet — agent hasn't started or steps will appear here.
    </p>
  );

  return (
    <div className="space-y-1.5 max-h-96 overflow-y-auto scrollbar-thin pr-1">
      {steps.map((step, i) => (
        <StepCard key={step.id} step={step} isLast={i === steps.length - 1} />
      ))}
    </div>
  );
}
