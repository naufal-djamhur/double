"use client";
import { CocoAvatar } from "./CocoAvatar";

const AGENT_META: Record<string, { name: string; color: string }> = {
  coco:       { name: "Coco",            color: "text-primary" },
  researcher: { name: "Research Agent",  color: "text-blue-500" },
  teacher:    { name: "Teacher",         color: "text-emerald-500" },
  coding:     { name: "Code Agent",      color: "text-orange-500" },
  pm:         { name: "PM Agent",        color: "text-purple-500" },
  scraping:   { name: "Scraper",         color: "text-green-500" },
  reasoning:  { name: "Reasoning Agent", color: "text-amber-500" },
};

interface Props {
  role: string;
  content: string;
}

export function StreamingBubble({ role, content }: Props) {
  const meta = AGENT_META[role] ?? AGENT_META.coco;

  return (
    <div className="flex gap-2.5 items-start">
      <CocoAvatar size="sm" pulse className="mt-0.5 shrink-0" />
      <div className="flex-1 min-w-0 max-w-[85%]">
        <div className="flex items-center gap-2 mb-1">
          <span className={`text-xs font-semibold ${meta.color}`}>{meta.name}</span>
          <span className="text-[10px] text-muted-foreground animate-pulse">typing…</span>
        </div>
        <div className="bg-card border border-primary/20 rounded-2xl rounded-tl-sm px-4 py-3 text-sm coco-prose relative">
          <div className="absolute inset-x-0 top-0 h-0.5 rounded-t-2xl bg-gradient-to-r from-purple-400 via-pink-400 to-purple-400 animate-pulse" />
          {content ? (
            <>
              <span className="whitespace-pre-wrap break-words">{content}</span>
              <span className="inline-block w-0.5 h-3.5 bg-primary animate-pulse ml-0.5 align-middle" />
            </>
          ) : (
            <div className="flex gap-1 items-center py-0.5">
              <span className="w-2 h-2 rounded-full bg-primary/60 animate-bounce" style={{ animationDelay: "0ms" }} />
              <span className="w-2 h-2 rounded-full bg-primary/60 animate-bounce" style={{ animationDelay: "150ms" }} />
              <span className="w-2 h-2 rounded-full bg-primary/60 animate-bounce" style={{ animationDelay: "300ms" }} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
