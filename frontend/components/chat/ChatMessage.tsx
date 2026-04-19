"use client";
import { useState, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import { CocoAvatar } from "./CocoAvatar";
import { ChatMessage as Msg } from "@/lib/types";
import { fmtTime } from "@/lib/tz";
import { Copy, Check, ClipboardCopy } from "lucide-react";

function useCopy(text: string) {
  const [copied, setCopied] = useState(false);
  const copy = useCallback(async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }, [text]);
  return { copied, copy };
}

function CopyBtn({ text, label = "Copy", className = "" }: { text: string; label?: string; className?: string }) {
  const { copied, copy } = useCopy(text);
  return (
    <button
      onClick={copy}
      className={`flex items-center gap-1 text-xs px-2 py-1 rounded-lg border transition-all ${
        copied
          ? "border-green-400 text-green-600 bg-green-50 dark:bg-green-900/20"
          : "border-border text-muted-foreground bg-card hover:bg-accent"
      } ${className}`}
    >
      {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
      {copied ? "Copied!" : label}
    </button>
  );
}

function CodeBlock({ children }: { children: React.ReactNode }) {
  const text = String(children).replace(/\n$/, "");
  const { copied, copy } = useCopy(text);
  return (
    <div className="relative group my-2 rounded-lg overflow-hidden border border-border">
      <div className="flex items-center justify-between px-3 py-1.5 bg-muted/80 border-b border-border">
        <span className="text-[10px] text-muted-foreground font-mono">code</span>
        <button onClick={copy} className="text-[10px] text-muted-foreground hover:text-foreground flex items-center gap-1">
          {copied ? <><Check className="w-3 h-3 text-green-500" /> Copied</> : <><Copy className="w-3 h-3" /> Copy</>}
        </button>
      </div>
      <pre className="bg-[#1e1e2e] text-[#cdd6f4] p-3 overflow-x-auto text-xs font-mono leading-relaxed">
        <code>{children}</code>
      </pre>
    </div>
  );
}

function isPRD(content: string): boolean {
  return content.includes("# PRD:") || content.includes("## Acceptance Criteria");
}

function PRDCard({ content }: { content: string }) {
  const [expanded, setExpanded] = useState(true);
  const titleMatch = content.match(/^#\s+PRD:\s+(.+)$/m);
  const title = titleMatch?.[1] ?? "PRD";

  return (
    <div className="w-full rounded-xl border border-primary/20 bg-card overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2.5 bg-primary/5 border-b border-primary/20">
        <div className="flex items-center gap-2">
          <CocoAvatar size="xs" />
          <ClipboardCopy className="w-4 h-4 text-primary" />
          <span className="text-sm font-semibold text-primary">{title}</span>
        </div>
        <div className="flex items-center gap-2">
          <CopyBtn text={content} label="Copy PRD" />
          <button onClick={() => setExpanded((e) => !e)} className="text-xs text-muted-foreground hover:text-foreground px-2 py-1 rounded hover:bg-accent">
            {expanded ? "Collapse" : "Expand"}
          </button>
        </div>
      </div>
      {expanded && (
        <div className="px-4 py-3 coco-prose prose prose-sm dark:prose-invert max-w-none text-sm overflow-x-auto">
          <ReactMarkdown components={{
            code({ children, className }) {
              return !className
                ? <code className="bg-muted px-1.5 py-0.5 rounded font-mono text-xs">{children}</code>
                : <CodeBlock>{children}</CodeBlock>;
            },
            pre({ children }) { return <>{children}</>; },
          }}>{content}</ReactMarkdown>
        </div>
      )}
      <div className="px-4 py-2 bg-muted/50 border-t border-border flex items-center justify-between">
        <p className="text-[10px] text-muted-foreground">
          Tip: Copy with prompt → paste in chat → "Implement this PRD"
        </p>
        <CopyBtn text={`Implement this PRD:\n\n${content}`} label="Copy with prompt" className="text-[10px]" />
      </div>
    </div>
  );
}

const AGENT_META: Record<string, { name: string; color: string }> = {
  coco:       { name: "Coco",            color: "text-primary" },
  researcher: { name: "Research Agent",  color: "text-blue-500" },
  teacher:    { name: "Teacher",         color: "text-emerald-500" },
  coding:     { name: "Code Agent",      color: "text-orange-500" },
  pm:         { name: "PM Agent",        color: "text-purple-500" },
  scraping:   { name: "Scraper",         color: "text-green-500" },
  reasoning:  { name: "Reasoning Agent", color: "text-amber-500" },
  qa:         { name: "QA",              color: "text-violet-500" },
};

export function ChatMessage({ msg }: { msg: Msg }) {
  const isUser = msg.role === "user";
  const agentMeta = AGENT_META[msg.role];
  const isCoco = !!agentMeta;
  const { copied, copy } = useCopy(msg.content);

  const time = fmtTime(msg.created_at);

  const agentName = agentMeta?.name ?? "Coco";
  const agentColor = agentMeta?.color ?? "text-primary";

  // PRD special card
  if (isCoco && isPRD(msg.content)) {
    return (
      <div className="flex gap-2.5 items-start">
        <CocoAvatar size="sm" className="mt-0.5" />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <span className={`text-xs font-semibold ${agentColor}`}>{agentName}</span>
            <span className="text-[10px] text-muted-foreground">{time}</span>
          </div>
          <PRDCard content={msg.content} />
        </div>
      </div>
    );
  }

  // Agent message
  if (isCoco) {
    return (
      <div className="flex gap-2.5 items-start group">
        <CocoAvatar size="sm" className="mt-0.5 shrink-0" />
        <div className="flex-1 min-w-0 max-w-[85%]">
          <div className="flex items-center gap-2 mb-1">
            <span className={`text-xs font-semibold ${agentColor}`}>{agentName}</span>
            <span className="text-[10px] text-muted-foreground">{time}</span>
            <button
              onClick={copy}
              className="opacity-0 group-hover:opacity-100 transition-opacity p-0.5 rounded hover:bg-accent ml-auto"
            >
              {copied ? <Check className="w-3 h-3 text-green-500" /> : <Copy className="w-3 h-3 text-muted-foreground" />}
            </button>
          </div>
          <div className="bg-card border border-border rounded-2xl rounded-tl-sm px-4 py-3 text-sm coco-prose">
            <ReactMarkdown components={{
              code({ children, className }) {
                return !className
                  ? <code>{children}</code>
                  : <CodeBlock>{children}</CodeBlock>;
              },
              pre({ children }) { return <>{children}</>; },
              p({ children }) { return <p>{children}</p>; },
            }}>{msg.content}</ReactMarkdown>
          </div>
        </div>
      </div>
    );
  }

  // User message
  return (
    <div className="flex gap-2.5 items-start justify-end group">
      <div className="max-w-[80%] min-w-0">
        <div className="flex items-center gap-2 mb-1 justify-end">
          <button
            onClick={copy}
            className="opacity-0 group-hover:opacity-100 transition-opacity p-0.5 rounded hover:bg-accent"
          >
            {copied ? <Check className="w-3 h-3 text-green-500" /> : <Copy className="w-3 h-3 text-muted-foreground" />}
          </button>
          <span className="text-[10px] text-muted-foreground">{time}</span>
          <span className="text-xs font-semibold text-muted-foreground">You</span>
        </div>
        <div className="coco-gradient text-white rounded-2xl rounded-tr-sm px-4 py-3 text-sm leading-relaxed">
          {msg.content}
        </div>
      </div>
    </div>
  );
}
