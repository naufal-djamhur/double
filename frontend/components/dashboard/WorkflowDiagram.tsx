"use client";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, MemoryStatus } from "@/lib/api";
import { CocoAvatar } from "@/components/chat/CocoAvatar";
import {
  Brain,
  MessageSquare,
  Users,
  Search,
  Sparkles,
  Bot,
  Database,
  ArrowDown,
  Activity,
  ChevronDown,
  ChevronRight,
  Trash2,
  RefreshCw,
} from "lucide-react";

interface WorkflowNodeProps {
  icon: React.ReactNode;
  label: string;
  sublabel?: string;
  active?: boolean;
  stat?: string;
  color?: string;
  children?: React.ReactNode;
}

function WorkflowNode({
  icon,
  label,
  sublabel,
  active,
  stat,
  color = "primary",
  children,
}: WorkflowNodeProps) {
  return (
    <div
      className={`
        relative flex items-start gap-3 px-4 py-3 rounded-xl border
        transition-all duration-300
        ${active ? "node-active border-primary/40 bg-primary/5" : "border-border bg-card/50"}
      `}
    >
      <div
        className={`
          w-9 h-9 rounded-lg flex items-center justify-center shrink-0
          ${active ? "bg-primary/15 text-primary" : "bg-muted text-muted-foreground"}
        `}
      >
        {icon}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-foreground">{label}</span>
          {stat && (
            <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-primary/10 text-primary">
              {stat}
            </span>
          )}
        </div>
        {sublabel && (
          <p className="text-xs text-muted-foreground mt-0.5 leading-relaxed">
            {sublabel}
          </p>
        )}
        {children && <div className="mt-2">{children}</div>}
      </div>
    </div>
  );
}

function FlowArrow() {
  return (
    <div className="flex justify-center py-1">
      <div className="flex flex-col items-center">
        <div className="w-px h-4 bg-gradient-to-b from-primary/40 to-primary/20" />
        <ArrowDown className="w-3.5 h-3.5 text-primary/40" />
      </div>
    </div>
  );
}

function BranchLine({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 py-1 pl-6">
      <div className="w-4 border-t border-dashed border-primary/30" />
      <span className="text-[10px] text-muted-foreground font-medium uppercase tracking-wider">
        {label}
      </span>
    </div>
  );
}

export function WorkflowDiagram() {
  const [expanded, setExpanded] = useState(true);
  const [clearing, setClearing] = useState(false);

  const { data: status, refetch, isLoading } = useQuery({
    queryKey: ["memory-status"],
    queryFn: api.getMemoryStatus,
    refetchInterval: 10_000,
    refetchOnWindowFocus: false,
  });

  const handleClear = async () => {
    if (!confirm("Clear all conversation memory? Entities and facts will be preserved.")) return;
    setClearing(true);
    try {
      await api.clearMemory();
      await refetch();
    } finally {
      setClearing(false);
    }
  };

  const convTurns = status?.conversation?.total_turns ?? 0;
  const entityCount = status?.entities?.total ?? 0;
  const factCount = status?.facts?.total ?? 0;

  return (
    <div className="space-y-1">
      {/* Header */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center gap-2 px-3 py-2 text-left hover:bg-accent/50 rounded-lg transition-colors"
      >
        {expanded ? (
          <ChevronDown className="w-4 h-4 text-muted-foreground" />
        ) : (
          <ChevronRight className="w-4 h-4 text-muted-foreground" />
        )}
        <Brain className="w-4 h-4 text-primary" />
        <span className="text-sm font-semibold text-foreground">Memory Workflow</span>
        <span className="text-[10px] text-muted-foreground ml-auto">
          {convTurns} turns · {entityCount} entities · {factCount} facts
        </span>
      </button>

      {expanded && (
        <div className="space-y-1 px-1">
          {/* ── Input Node ── */}
          <WorkflowNode
            icon={<MessageSquare className="w-4 h-4" />}
            label="You (Chat UI)"
            sublabel="User message enters the pipeline"
            active={convTurns > 0}
            stat={convTurns > 0 ? `${convTurns} messages` : undefined}
          />

          <FlowArrow />

          {/* ── Memory Manager ── */}
          <WorkflowNode
            icon={<Brain className="w-4 h-4" />}
            label="Memory Manager"
            sublabel="Processes, indexes, and extracts knowledge from every message"
            active
          >
            {/* Sub-branches */}
            <div className="space-y-1.5 mt-1">
              {/* Conversation History */}
              <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-muted/50 border border-border/50">
                <Database className="w-3.5 h-3.5 text-blue-500" />
                <div className="flex-1 min-w-0">
                  <span className="text-xs font-medium">Conversation History</span>
                  <span className="text-[10px] text-muted-foreground ml-1.5">SQLite</span>
                </div>
                <span className="text-[10px] font-mono text-muted-foreground">
                  {status?.conversation?.total_tokens ?? 0} tokens
                </span>
              </div>

              {/* Entity Memory */}
              <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-muted/50 border border-border/50">
                <Users className="w-3.5 h-3.5 text-emerald-500" />
                <div className="flex-1 min-w-0">
                  <span className="text-xs font-medium">Entity Memory</span>
                  <span className="text-[10px] text-muted-foreground ml-1.5">
                    people, projects, companies
                  </span>
                </div>
                <span className="text-[10px] font-mono text-muted-foreground">
                  {entityCount} tracked
                </span>
              </div>

              {/* Semantic Search */}
              <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-muted/50 border border-border/50">
                <Search className="w-3.5 h-3.5 text-violet-500" />
                <div className="flex-1 min-w-0">
                  <span className="text-xs font-medium">Semantic Search</span>
                  <span className="text-[10px] text-muted-foreground ml-1.5">
                    embeddings
                  </span>
                </div>
                <span className="text-[10px] font-mono text-muted-foreground">
                  nomic-embed-text
                </span>
              </div>

              {/* Auto-extraction */}
              <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-muted/50 border border-border/50">
                <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                <div className="flex-1 min-w-0">
                  <span className="text-xs font-medium">Auto-extraction</span>
                  <span className="text-[10px] text-muted-foreground ml-1.5">
                    LLM-powered facts
                  </span>
                </div>
                <span className="text-[10px] font-mono text-muted-foreground">
                  {factCount} facts
                </span>
              </div>
            </div>
          </WorkflowNode>

          <FlowArrow />

          {/* ── Orchestrator ── */}
          <WorkflowNode
            icon={<Activity className="w-4 h-4" />}
            label="Orchestrator"
            sublabel="Injects personalized context from memory into agent prompts"
            active
          />

          <FlowArrow />

          {/* ── Agent Execution ── */}
          <WorkflowNode
            icon={<Bot className="w-4 h-4" />}
            label="Agents Execute"
            sublabel="Coco + specialized agents run with your personal context"
            active
          >
            <div className="flex items-center gap-1.5 flex-wrap mt-1">
              {["Chat", "Research", "Scraping", "Code", "PM", "Teaching", "Build"].map(
                (skill) => (
                  <span
                    key={skill}
                    className="text-[10px] px-2 py-0.5 rounded-full bg-primary/8 text-primary border border-primary/15 font-medium"
                  >
                    {skill}
                  </span>
                )
              )}
            </div>
          </WorkflowNode>

          {/* ── Entity List (if any) ── */}
          {status?.entities?.items && status.entities.items.length > 0 && (
            <div className="mt-3 px-2">
              <h4 className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1.5">
                Tracked Entities
              </h4>
              <div className="space-y-1">
                {status.entities.items.slice(0, 8).map((e, i) => (
                  <div
                    key={i}
                    className="flex items-center gap-2 text-xs px-2 py-1 rounded-lg bg-muted/30"
                  >
                    <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-primary/10 text-primary capitalize">
                      {e.type}
                    </span>
                    <span className="font-medium text-foreground truncate">{e.name}</span>
                    <span className="text-muted-foreground ml-auto text-[10px]">
                      ×{e.mentions}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* ── Actions ── */}
          <div className="flex items-center gap-2 mt-3 px-2 pt-2 border-t border-border/50">
            <button
              onClick={() => refetch()}
              disabled={isLoading}
              className="flex items-center gap-1 text-[10px] text-muted-foreground hover:text-foreground px-2 py-1 rounded-md hover:bg-accent transition-colors"
            >
              <RefreshCw className={`w-3 h-3 ${isLoading ? "animate-spin" : ""}`} />
              Refresh
            </button>
            <button
              onClick={handleClear}
              disabled={clearing}
              className="flex items-center gap-1 text-[10px] text-red-500 hover:text-red-600 px-2 py-1 rounded-md hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
            >
              <Trash2 className="w-3 h-3" />
              Clear History
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
