"use client";
import { PipelineNode, AgentNodeStatus } from "@/lib/types";
import { Globe, User, ArrowRight, Loader2, Code2, Brain, Bot } from "lucide-react";

// ── Config ────────────────────────────────────────────────────────────────────

const NODE_META: Record<string, {
  label: string;
  Icon: React.ElementType;
  color: string;
  ring: string;
}> = {
  scraping: {
    label: "Scraper",
    Icon: Globe,
    color: "text-green-500",
    ring: "ring-green-400/60",
  },
  coding: {
    label: "Coder",
    Icon: Code2,
    color: "text-orange-500",
    ring: "ring-orange-400/60",
  },
  reasoning: {
    label: "Reasoner",
    Icon: Brain,
    color: "text-amber-500",
    ring: "ring-amber-400/60",
  },
  coco: {
    label: "Coco",
    Icon: Bot,
    color: "text-primary",
    ring: "ring-primary/60",
  },
  user: {
    label: "User",
    Icon: User,
    color: "text-blue-400",
    ring: "ring-blue-400/60",
  },
};

const STATUS_BG: Record<AgentNodeStatus, string> = {
  idle:   "bg-muted border-border text-muted-foreground",
  active: "bg-primary/10 border-primary/40 text-foreground",
  done:   "bg-green-50 border-green-300 text-green-700 dark:bg-green-900/20 dark:border-green-700 dark:text-green-400",
  error:  "bg-red-50 border-red-300 text-red-700 dark:bg-red-900/20 dark:border-red-700 dark:text-red-400",
};

// ── Sub-components ────────────────────────────────────────────────────────────

function Node({ node }: { node: PipelineNode }) {
  const meta = NODE_META[node.agent] ?? { label: node.agent, Icon: Globe, color: "text-gray-400", ring: "" };
  const { Icon } = meta;
  const isActive = node.status === "active";

  return (
    <div className="flex flex-col items-center gap-1 min-w-[72px]">
      <div
        className={[
          "relative flex items-center justify-center w-10 h-10 rounded-full border-2 transition-all duration-300",
          STATUS_BG[node.status],
          isActive ? `ring-2 ${meta.ring} animate-pulse` : "",
        ].join(" ")}
      >
        {isActive
          ? <Loader2 className={`w-4 h-4 ${meta.color} animate-spin`} />
          : <Icon className={`w-4 h-4 ${node.status === "idle" ? "text-muted-foreground" : meta.color}`} />
        }
      </div>
      <span className="text-[10px] font-medium text-center leading-tight">{meta.label}</span>
      {node.detail && (
        <span className="text-[9px] text-muted-foreground text-center max-w-[80px] truncate" title={node.detail}>
          {node.detail}
        </span>
      )}
    </div>
  );
}

function Arrow({ active, count }: { active?: boolean; count?: number }) {
  return (
    <div className="flex flex-col items-center gap-0.5 pb-4">
      <div className={`flex items-center gap-0.5 ${active ? "text-primary" : "text-muted-foreground/40"}`}>
        <div className={`h-px w-8 ${active ? "bg-primary" : "bg-border"} transition-colors`} />
        <ArrowRight className="w-3 h-3" />
      </div>
      {count !== undefined && (
        <span className={`text-[9px] font-mono ${active ? "text-primary" : "text-muted-foreground"}`}>
          {count} rec
        </span>
      )}
    </div>
  );
}

// ── Main export ────────────────────────────────────────────────────────────────

interface Props {
  nodes: PipelineNode[];
  recordsCount?: number;
}

export function AgentPipeline({ nodes, recordsCount }: Props) {
  const lastDoneIdx = nodes.reduce((acc, n, i) => n.status === "done" ? i : acc, -1);

  const userNode: PipelineNode = {
    agent: "user",
    status: nodes.every((n) => n.status === "done") ? "done" : "idle",
    detail: nodes.every((n) => n.status === "done") ? "Done" : undefined,
  };

  const displayNodes = [...nodes.filter((n) => n.agent !== "user" && n.agent !== "qa"), userNode];

  return (
    <div className="flex items-center gap-1 flex-wrap px-3 py-2 bg-muted/40 rounded-lg border border-border/60">
      {displayNodes.map((node, i) => {
        const isLastReal = i === displayNodes.length - 2;
        const arrowActive = i <= lastDoneIdx || (i < displayNodes.length - 1 && displayNodes[i].status === "done");
        return (
          <div key={`${node.agent}-${i}`} className="flex items-center gap-1">
            <Node node={node} />
            {i < displayNodes.length - 1 && (
              <Arrow
                active={arrowActive}
                count={isLastReal && arrowActive ? recordsCount : undefined}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
