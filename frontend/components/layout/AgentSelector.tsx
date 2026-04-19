"use client";
import { useChatStore } from "@/stores/chatStore";
import { AgentType } from "@/lib/types";

const AGENTS: { value: AgentType | undefined; label: string; color: string }[] = [
  { value: undefined, label: "Auto", color: "text-gray-500" },
  { value: "pm", label: "PM Agent", color: "text-purple-500" },
  { value: "coding", label: "Coding", color: "text-blue-500" },
  { value: "scraping", label: "Scraping", color: "text-green-500" },
];

export function AgentSelector() {
  const { forcedAgent, setForcedAgent } = useChatStore();

  return (
    <select
      value={forcedAgent ?? ""}
      onChange={(e) => setForcedAgent((e.target.value as AgentType) || undefined)}
      className="text-xs border border-border rounded px-2 py-1 bg-card text-foreground focus:outline-none"
    >
      {AGENTS.map((a) => (
        <option key={a.label} value={a.value ?? ""}>{a.label}</option>
      ))}
    </select>
  );
}
