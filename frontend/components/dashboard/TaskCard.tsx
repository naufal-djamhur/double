"use client";
import { useState, useEffect, useCallback } from "react";
import { Task } from "@/lib/types";
import { TaskProgress } from "./TaskProgress";
import { ActionLog } from "./ActionLog";
import { ReActViewer } from "./ReActViewer";
import { DataPreview } from "./DataPreview";
import { ScreenshotGallery } from "./ScreenshotGallery";
import { AgentPipeline } from "./AgentPipeline";
import { useTaskUpdates } from "@/hooks/useTaskUpdates";
import { useWsStore } from "@/stores/wsStore";
import { useTaskStore } from "@/stores/taskStore";
import { api } from "@/lib/api";
import {
  ChevronDown, ChevronRight, Download, XCircle,
  Copy, Check, Bot, Code2, Globe, Cpu,
  Loader2, FileCode2, Terminal, Brain,
} from "lucide-react";

// ── Constants ─────────────────────────────────────────────────────────────────

const STATUS_STYLE: Record<string, { badge: string; border: string }> = {
  pending:    { badge: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/50 dark:text-yellow-300",    border: "border-border" },
  planning:   { badge: "bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300",            border: "border-blue-300 dark:border-blue-800" },
  executing:  { badge: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/50 dark:text-indigo-300",    border: "border-indigo-300 dark:border-indigo-800" },
  extracting: { badge: "bg-orange-100 text-orange-700 dark:bg-orange-900/50 dark:text-orange-300",    border: "border-orange-300 dark:border-orange-800" },
  paginating: { badge: "bg-cyan-100 text-cyan-700 dark:bg-cyan-900/50 dark:text-cyan-300",            border: "border-cyan-300 dark:border-cyan-800" },
  validating: { badge: "bg-violet-100 text-violet-700 dark:bg-violet-900/50 dark:text-violet-300",    border: "border-violet-300 dark:border-violet-800" },
  done:       { badge: "bg-green-100 text-green-700 dark:bg-green-900/50 dark:text-green-300",        border: "border-green-300 dark:border-green-800" },
  failed:     { badge: "bg-red-100 text-red-700 dark:bg-red-900/50 dark:text-red-300",                border: "border-red-300 dark:border-red-800" },
  paused:     { badge: "bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400",               border: "border-border" },
  cancelled:  { badge: "bg-gray-100 text-gray-400 dark:bg-gray-800/50 dark:text-gray-500",            border: "border-border" },
};

const STATUS_ICON: Record<string, string> = {
  pending: "🟡", planning: "🔵", executing: "🟢", extracting: "🟠",
  paginating: "🔵", validating: "🔍", done: "✅", failed: "🔴", paused: "⏸️", cancelled: "⛔",
};

const AGENT_META: Record<string, { color: string; icon: React.ElementType; label: string }> = {
  pm:        { color: "text-purple-500", icon: Brain,    label: "PM Agent"        },
  coding:    { color: "text-blue-500",   icon: Code2,    label: "Code Agent"      },
  scraping:  { color: "text-green-500",  icon: Globe,    label: "Scraper Agent"   },
  reasoning: { color: "text-amber-500",  icon: Brain,    label: "Reasoning Agent" },
  build:     { color: "text-orange-500", icon: Cpu,      label: "Build"           },
  auto:      { color: "text-gray-400",   icon: Bot,      label: "Auto"            },
  coco:      { color: "text-primary",    icon: Bot,      label: "Coco"            },
};

const TOOL_ICON: Record<string, React.ElementType> = {
  file_write: FileCode2,
  file_read:  FileCode2,
  shell_exec: Terminal,
  default:    Brain,
};

const ACTIVE_STATUSES = new Set(["pending","planning","executing","extracting","paginating","validating"]);

// ── Copy button ───────────────────────────────────────────────────────────────

function CopyBtn({ text, className = "" }: { text: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = useCallback(async (e: React.MouseEvent) => {
    e.stopPropagation();
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }, [text]);

  return (
    <button
      onClick={copy}
      title="Copy"
      className={`p-1 rounded hover:bg-accent transition-colors ${className}`}
    >
      {copied
        ? <Check className="w-3.5 h-3.5 text-green-500" />
        : <Copy className="w-3.5 h-3.5 text-muted-foreground" />}
    </button>
  );
}

// ── Elapsed timer (live while active) ────────────────────────────────────────

// SQLite stores timestamps without timezone info; always treat them as UTC.
function parseUTC(s: string): number {
  return new Date(s && !s.endsWith("Z") ? s + "Z" : s).getTime();
}

const TERMINAL_STATUSES = new Set(["done", "failed", "cancelled", "paused"]);

function useElapsed(createdAt: string, completedAt: string | null, status: string) {
  const isTerminal = TERMINAL_STATUSES.has(status);

  const calc = () => {
    const start = parseUTC(createdAt);
    const end   = completedAt ? parseUTC(completedAt) : Date.now();
    return Math.max(0, Math.round((end - start) / 1000));
  };

  const [secs, setSecs] = useState(calc);

  useEffect(() => {
    setSecs(calc());
    // Stop ticking for terminal statuses — elapsed is frozen.
    if (isTerminal || completedAt) return;
    const id = setInterval(() => setSecs(calc()), 1000);
    return () => clearInterval(id);
  }, [createdAt, completedAt, isTerminal]); // eslint-disable-line react-hooks/exhaustive-deps

  if (secs < 60) return `${secs}s`;
  if (secs < 3600) return `${Math.floor(secs / 60)}m ${secs % 60}s`;
  return `${Math.floor(secs / 3600)}h ${Math.floor((secs % 3600) / 60)}m`;
}

// ── Main component ────────────────────────────────────────────────────────────

interface Props { task: Task; }

export function TaskCard({ task: initialTask }: Props) {
  const [open, setOpen]       = useState(false);
  const [activeTab, setTab]   = useState<"react"|"actions"|"data"|"screenshots">("react");

  const { task, screenshots } = useTaskUpdates(initialTask.id);
  const liveAction             = useWsStore((s) => s.liveActions[initialTask.id]);
  const pipelineNodes          = useTaskStore((s) => s.pipeline[initialTask.id]);
  const t = task ?? initialTask;

  const isScrapingTask = t.agent_type === "scraping";
  const scraperRecords = (t.result as any)?.records?.length ?? 0;

  const elapsed  = useElapsed(t.created_at, t.completed_at, t.status);
  const isActive = ACTIVE_STATUSES.has(t.status);
  const style    = STATUS_STYLE[t.status] ?? STATUS_STYLE.pending;
  const agentMeta = AGENT_META[t.agent_type] ?? AGENT_META.auto;
  const AgentIcon = agentMeta.icon;
  const LiveIcon  = TOOL_ICON[liveAction?.tool ?? ""] ?? TOOL_ICON.default;

  const downloadJSON = async (e: React.MouseEvent) => {
    e.stopPropagation();
    const res = await api.downloadResults(t.id, "json");
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `${t.id}.json`; a.click();
  };
  const downloadCSV = async (e: React.MouseEvent) => {
    e.stopPropagation();
    const res = await api.downloadResults(t.id, "csv");
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `${t.id}.csv`; a.click();
  };

  return (
    <div className={[
      "rounded-xl bg-card overflow-hidden border transition-all duration-300",
      style.border,
      isActive ? "shadow-sm" : "",
    ].join(" ")}>

      {/* Active glow strip */}
      {isActive && (
        <div className="h-0.5 w-full bg-gradient-to-r from-primary via-blue-400 to-primary animate-pulse" />
      )}

      {/* ── Header ── */}
      <div
        className="px-4 py-3 cursor-pointer select-none"
        onClick={() => setOpen((o) => !o)}
      >
        <div className="flex items-start gap-2">
          {/* Expand toggle */}
          <div className="mt-0.5 shrink-0">
            {open
              ? <ChevronDown className="w-4 h-4 text-muted-foreground" />
              : <ChevronRight className="w-4 h-4 text-muted-foreground" />}
          </div>

          {/* Content */}
          <div className="flex-1 min-w-0">
            {/* Top row: agent + status + time + tokens */}
            <div className="flex items-center gap-2 flex-wrap">
              <span className={`flex items-center gap-1 text-xs font-medium ${agentMeta.color}`}>
                <AgentIcon className="w-3 h-3" />
                {agentMeta.label}
              </span>

              <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${style.badge}`}>
                {STATUS_ICON[t.status]} {t.status}
              </span>

              {isActive && <Loader2 className="w-3 h-3 text-primary animate-spin" />}

              <span className="text-xs text-muted-foreground font-mono">{elapsed}</span>

              {t.token_usage > 0 && (
                <span className="text-xs text-muted-foreground">
                  {t.token_usage.toLocaleString()} tok
                </span>
              )}
            </div>

            {/* Title row with copy */}
            <div className="flex items-center gap-1 mt-1 min-w-0">
              <p className="text-sm font-medium truncate flex-1">{t.title}</p>
              <CopyBtn text={t.goal} className="shrink-0" />
            </div>

            {/* Step counter for build tasks */}
            {t.total_steps > 0 && (
              <p className="text-[10px] text-muted-foreground mt-0.5">
                {t.current_step} / {t.total_steps} files
              </p>
            )}
          </div>

          {/* Action buttons */}
          <div className="flex gap-1 shrink-0" onClick={(e) => e.stopPropagation()}>
            {t.status === "done" && (
              <>
                <button onClick={downloadJSON} className="p-1 hover:bg-accent rounded" title="Download JSON">
                  <Download className="w-3.5 h-3.5 text-muted-foreground" />
                </button>
                {t.result && (
                  <CopyBtn text={JSON.stringify(t.result, null, 2)} />
                )}
              </>
            )}
            {isActive && (
              <button
                onClick={() => api.cancelTask(t.id)}
                className="p-1 hover:bg-accent rounded"
                title="Cancel"
              >
                <XCircle className="w-3.5 h-3.5 text-red-400" />
              </button>
            )}
          </div>
        </div>

        {/* ── Progress (active tasks + failed) ── */}
        {(isActive || t.status === "failed" || t.status === "cancelled") && (
          <div className="mt-3">
            <TaskProgress task={t} currentFile={isActive ? liveAction?.current_file : undefined} />
          </div>
        )}

        {/* ── Live action strip ── */}
        {isActive && liveAction && (
          <div className="mt-2 flex items-center gap-2 px-2 py-1.5 bg-primary/5 rounded-lg border border-primary/10">
            <LiveIcon className="w-3 h-3 text-primary shrink-0" />
            <p className="text-[11px] text-primary font-medium truncate">
              {liveAction.description}
            </p>
            <span className="text-[10px] text-muted-foreground shrink-0 font-mono">
              #{liveAction.iteration}
            </span>
          </div>
        )}

        {/* ── Live thought ── */}
        {isActive && liveAction?.thought && (
          <div className="mt-1.5 px-2 py-1 bg-muted/50 rounded text-[10px] text-muted-foreground italic truncate">
            💭 {liveAction.thought.slice(0, 120)}
          </div>
        )}

        {/* ── Agent pipeline (scraping tasks) ── */}
        {isScrapingTask && pipelineNodes && (
          <div className="mt-2">
            <AgentPipeline
              nodes={pipelineNodes}
              recordsCount={scraperRecords || undefined}
            />
          </div>
        )}

        {/* ── Error ── */}
        {t.status === "failed" && t.error && (
          <div className="mt-2 flex items-start gap-2 p-2 bg-red-50 dark:bg-red-900/20 rounded-lg">
            <p className="text-xs text-red-600 dark:text-red-400 flex-1">{t.error}</p>
            <CopyBtn text={t.error} />
          </div>
        )}

        {/* ── Done summary ── */}
        {t.status === "done" && t.result && (
          <div className="mt-2 text-[10px] text-green-600 dark:text-green-400 font-medium">
            {Array.isArray((t.result as any).files_written)
              ? `✓ ${(t.result as any).files_written.length} files written · ${(t.result as any).total_tokens?.toLocaleString() ?? 0} tokens`
              : Array.isArray((t.result as any).records)
              ? `✓ ${(t.result as any).records.length} records extracted`
              : "✓ Completed"}
          </div>
        )}
      </div>

      {/* ── Expanded detail ── */}
      {open && (
        <div className="border-t border-border px-4 py-3">
          {/* Goal text — full, copyable */}
          <div className="mb-3 flex items-start gap-2">
            <p className="text-xs text-muted-foreground flex-1 whitespace-pre-wrap break-words">
              {t.goal.slice(0, 500)}{t.goal.length > 500 ? "…" : ""}
            </p>
            <CopyBtn text={t.goal} className="shrink-0 mt-0.5" />
          </div>

          {/* Detail tabs */}
          <div className="flex gap-1 mb-3 flex-wrap">
            {(["react", "actions", "data", "screenshots"] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => setTab(tab)}
                className={[
                  "text-xs px-2.5 py-1 rounded-lg capitalize font-medium transition-colors",
                  activeTab === tab
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground hover:bg-accent",
                ].join(" ")}
              >
                {tab === "react" ? "ReAct" : tab}
                {tab === "actions" && t.steps.length > 0 && (
                  <span className="ml-1 opacity-60">{t.steps.length}</span>
                )}
                {tab === "screenshots" && screenshots.length > 0 && (
                  <span className="ml-1 opacity-60">{screenshots.length}</span>
                )}
              </button>
            ))}

            {/* Download CSV if data exists */}
            {t.status === "done" && t.result && (
              <button
                onClick={downloadCSV}
                className="ml-auto text-xs px-2.5 py-1 rounded-lg bg-muted text-muted-foreground hover:bg-accent flex items-center gap-1"
              >
                <Download className="w-3 h-3" /> CSV
              </button>
            )}
          </div>

          {activeTab === "react"        && <ReActViewer steps={t.steps} />}
          {activeTab === "actions"      && <ActionLog steps={t.steps} />}
          {activeTab === "data"         && <DataPreview data={t.result} />}
          {activeTab === "screenshots"  && <ScreenshotGallery shots={screenshots} />}
        </div>
      )}
    </div>
  );
}
