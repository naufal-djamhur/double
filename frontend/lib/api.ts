import { Task, ChatMessage, AgentType } from "./types";

const BASE = "/api";

async function req<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

export const api = {
  sendMessage: (
    content: string,
    agent_type?: AgentType,
    file_path?: string,
    filename?: string,
  ) =>
    req<ChatMessage>("/chat/message", {
      method: "POST",
      body: JSON.stringify({ content, agent_type, file_path, filename }),
    }),

  getMessages: () => req<ChatMessage[]>("/chat/messages"),

  getTasks: () => req<Task[]>("/tasks"),

  getTask: (id: string) => req<Task>(`/tasks/${id}`),

  createTask: (goal: string, agent_type?: AgentType) =>
    req<Task>("/tasks", { method: "POST", body: JSON.stringify({ goal, agent_type }) }),

  cancelTask: (id: string) =>
    req<{ ok: boolean }>(`/tasks/${id}/cancel`, { method: "POST" }),

  downloadResults: (id: string, fmt: "json" | "csv" = "json") =>
    fetch(`${BASE}/tasks/${id}/download?fmt=${fmt}`),

  getAgentStatus: () =>
    req<{ model: string; vram: Record<string, number> }>("/agents/status"),

  uploadFile: async (file: File): Promise<{
    file_id: string;
    filename: string;
    path: string;
    size_bytes: number;
    extension: string;
  }> => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${BASE}/upload`, { method: "POST", body: fd });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error((err as any).detail || `Upload failed: ${res.status}`);
    }
    return res.json();
  },

  // ── Memory API ──────────────────────────────────────────────────────
  getMemoryStatus: () => req<MemoryStatus>("/memory/status"),
  getMemoryEntities: (type?: string) =>
    req<MemoryEntity[]>(`/memory/entities${type ? `?entity_type=${type}` : ""}`),
  getMemoryFacts: (entityName?: string) =>
    req<MemoryFact[]>(`/memory/facts${entityName ? `?entity_name=${entityName}` : ""}`),
  semanticSearch: (q: string) =>
    req<SemanticResult[]>(`/memory/search?q=${encodeURIComponent(q)}`),
  previewContext: (q: string) =>
    req<{ context: string }>(`/memory/context?q=${encodeURIComponent(q)}`),
  clearMemory: () => req<{ deleted_turns: number }>("/memory/clear", { method: "DELETE" }),
};

// ── Memory types ──────────────────────────────────────────────────────
export interface MemoryEntity {
  id: string;
  name: string;
  type: string;
  description: string;
  mentions: number;
  first_seen: string | null;
  last_seen: string | null;
}

export interface MemoryFact {
  fact: string;
  confidence: number;
  entity_id: string | null;
  created_at: string | null;
}

export interface SemanticResult {
  text: string;
  score: number;
  source_type: string;
  source_id: string;
}

export interface MemoryStatus {
  session_id: string;
  conversation: { total_turns: number; total_tokens: number };
  entities: { total: number; items: MemoryEntity[] };
  facts: { total: number; items: MemoryFact[] };
}
