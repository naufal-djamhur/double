"use client";
import { create } from "zustand";
import { AgentType, ChatMessage, WSEvent } from "@/lib/types";

interface StreamBuf {
  role: string;
  content: string;
  task_id: string;
}

interface ChatStore {
  messages: ChatMessage[];
  forcedAgent: AgentType | undefined;
  streaming: Record<string, StreamBuf>;
  setMessages: (msgs: ChatMessage[]) => void;
  addMessage: (m: ChatMessage) => void;
  setForcedAgent: (a: AgentType | undefined) => void;
  applyEvent: (e: WSEvent) => void;
}

/** Merge DB messages with locally-added WS/optimistic messages without duplicating. */
function mergeMessages(existing: ChatMessage[], incoming: ChatMessage[]): ChatMessage[] {
  const incomingIds = new Set(incoming.map((m) => m.id));
  // Keep local messages whose content isn't already in incoming (WS/optimistic)
  const localOnly = existing.filter((m) => {
    if (incomingIds.has(m.id)) return false; // DB has it — skip
    // Deduplicate by role+content so WS copy doesn't double-up with DB copy
    return !incoming.some((db) => db.role === m.role && db.content === m.content);
  });
  return [...incoming, ...localOnly].sort(
    (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
  );
}

export const useChatStore = create<ChatStore>((set) => ({
  messages: [],
  forcedAgent: undefined,
  streaming: {},

  setMessages(msgs) {
    set((s) => ({ messages: mergeMessages(s.messages, msgs) }));
  },

  addMessage(m) {
    set((s) => {
      // Prevent adding if same role+content already exists
      const exists = s.messages.some((e) => e.role === m.role && e.content === m.content);
      if (exists) return s;
      return { messages: [...s.messages, m] };
    });
  },

  setForcedAgent(a) { set({ forcedAgent: a }); },

  applyEvent(e) {
    if (e.event === "agent_message") {
      set((s) => {
        const exists = s.messages.some(
          (m) => m.role === e.role && m.content === e.content
        );
        if (exists) return s;
        const msg: ChatMessage = {
          id: `ws-${Date.now()}`,
          role: e.role,
          content: e.content,
          task_id: e.task_id,
          created_at: new Date().toISOString(),
        };
        return { messages: [...s.messages, msg] };
      });
    }

    if (e.event === "agent_stream_token") {
      set((s) => {
        const buf = s.streaming[e.task_id] ?? { role: e.role, content: "", task_id: e.task_id };
        return {
          streaming: {
            ...s.streaming,
            [e.task_id]: { ...buf, content: buf.content + e.token },
          },
        };
      });
    }

    if (e.event === "agent_stream_done") {
      const msg: ChatMessage = {
        id: `stream-${e.task_id}-${Date.now()}`,
        role: e.role,
        content: e.content,
        task_id: e.task_id,
        created_at: new Date().toISOString(),
      };
      set((s) => {
        const { [e.task_id]: _removed, ...restStreaming } = s.streaming;
        // Don't add if identical content already exists (race with DB refetch)
        const exists = s.messages.some(
          (m) => m.role === e.role && m.content === e.content
        );
        return {
          streaming: restStreaming,
          messages: exists ? s.messages : [...s.messages, msg],
        };
      });
    }
  },
}));
