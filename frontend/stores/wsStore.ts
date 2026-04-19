"use client";
import { create } from "zustand";
import { WSEvent } from "@/lib/types";

export interface LiveAction {
  tool: string;
  description: string;
  iteration: number;
  current_file?: string;
  thought?: string;
  timestamp: number;
}

interface WSStore {
  connected: boolean;
  events: WSEvent[];
  liveActions: Record<string, LiveAction>; // task_id → latest action
  ws: WebSocket | null;
  connect: () => void;
  disconnect: () => void;
  addEvent: (e: WSEvent) => void;
}

export const useWsStore = create<WSStore>((set, get) => ({
  connected: false,
  events: [],
  liveActions: {},
  ws: null,

  connect() {
    if (get().ws) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//localhost:8000/ws`);

    ws.onopen = () => set({ connected: true });
    ws.onclose = () => {
      set({ connected: false, ws: null });
      setTimeout(() => get().connect(), 3000);
    };
    ws.onerror = () => ws.close();
    ws.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data) as WSEvent;
        get().addEvent(event);
      } catch {}
    };

    set({ ws });
  },

  disconnect() {
    get().ws?.close();
    set({ ws: null, connected: false });
  },

  addEvent(e) {
    // Stream tokens bypass the events array to avoid re-rendering page.tsx on every token.
    if (e.event === "agent_stream_token") {
      import("./chatStore").then(({ useChatStore }) => {
        useChatStore.getState().applyEvent(e);
      });
      return;
    }

    set((s) => {
      const events = [...s.events.slice(-300), e];
      const liveActions = { ...s.liveActions };
      const tid = e.task_id;

      if (tid) {
        if (e.event === "agent_action") {
          const action = (e as any).action ?? {};
          const params = action.parameters ?? {};
          const file = params.path ?? params.file_path ?? params.url ?? params.selector ?? "";
          liveActions[tid] = {
            tool: action.tool ?? "thinking",
            description: _describeAction(action.tool, params),
            current_file: file,
            iteration: (e as any).iteration ?? 0,
            timestamp: Date.now(),
          };
        }

        if (e.event === "agent_thinking") {
          const prev = liveActions[tid] ?? { tool: "thinking", description: "", iteration: 0, timestamp: Date.now() };
          liveActions[tid] = {
            ...prev,
            thought: (e as any).thought ?? "",
            timestamp: Date.now(),
          };
        }

        if (e.event === "task_status_changed") {
          const currentFile = (e as any).current_file;
          if (currentFile) {
            liveActions[tid] = {
              tool: "file_write",
              description: `Writing ${currentFile}`,
              current_file: currentFile,
              iteration: (e as any).current_step ?? 0,
              timestamp: Date.now(),
            };
          }
          if (["done", "failed", "cancelled"].includes((e as any).status)) {
            delete liveActions[tid];
          }
        }
      }

      return { events, liveActions };
    });
  },
}));

function _describeAction(tool: string, params: Record<string, any>): string {
  switch (tool) {
    case "file_write": return `Writing ${params.path ?? "file"}`;
    case "file_read":  return `Reading ${params.path ?? "file"}`;
    case "shell_exec": return `Running: ${(params.command ?? "").slice(0, 60)}`;
    case "navigate":   return `Navigating to ${params.url ?? ""}`;
    case "click":      return `Clicking ${params.selector ?? ""}`;
    case "type_text":  return `Typing into ${params.selector ?? ""}`;
    case "extract":    return `Extracting: ${(params.prompt ?? "").slice(0, 60)}`;
    case "done":       return "Finishing task…";
    default:           return tool.replace(/_/g, " ");
  }
}
