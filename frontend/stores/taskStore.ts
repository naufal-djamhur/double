"use client";
import { create } from "zustand";
import { Task, WSEvent, PipelineNode, AgentNodeStatus } from "@/lib/types";

interface TaskStore {
  tasks: Record<string, Task>;
  screenshots: Record<string, string[]>;
  pipeline: Record<string, PipelineNode[]>;
  setTask: (t: Task) => void;
  setTasks: (ts: Task[]) => void;
  applyEvent: (e: WSEvent) => void;
}

function initPipeline(agents?: string[]): PipelineNode[] {
  if (agents && agents.length > 0) {
    return agents.map((a) => ({ agent: a, status: "idle" as AgentNodeStatus }));
  }
  return [{ agent: "scraping", status: "idle" }];
}

function setPipelineNode(
  nodes: PipelineNode[],
  agent: string,
  status: AgentNodeStatus,
  detail?: string,
): PipelineNode[] {
  return nodes.map((n) => (n.agent === agent ? { ...n, status, detail: detail ?? n.detail } : n));
}

export const useTaskStore = create<TaskStore>((set) => ({
  tasks: {},
  screenshots: {},
  pipeline: {},

  setTask(t) {
    set((s) => ({ tasks: { ...s.tasks, [t.id]: t } }));
  },

  setTasks(ts) {
    const map: Record<string, Task> = {};
    ts.forEach((t) => (map[t.id] = t));
    set({ tasks: map });
  },

  applyEvent(e) {
    if (!e.task_id) return;
    const tid = e.task_id;

    set((s) => {
      const task = s.tasks[tid] ? { ...s.tasks[tid] } : null;
      const shots = { ...s.screenshots };
      const pipeline = { ...s.pipeline };

      // Ensure pipeline entry exists
      if (!pipeline[tid]) pipeline[tid] = initPipeline();

      // ── gateway_route — build pipeline from actual agents used ───────────
      if (e.event === "gateway_route") {
        const agents = (e as any).agents as string[];
        if (agents?.length) {
          pipeline[tid] = initPipeline(agents);
        }
      }

      // ── task_status_changed ────────────────────────────────────────────────
      if (e.event === "task_status_changed") {
        if (task) task.status = (e as any).status;

        const status = (e as any).status as string;
        const activeAgent = pipeline[tid]?.find((n) => n.status === "active")?.agent
          ?? pipeline[tid]?.[0]?.agent
          ?? "scraping";
        if (["pending","planning","executing","extracting","paginating"].includes(status)) {
          pipeline[tid] = setPipelineNode(pipeline[tid], activeAgent, "active");
        }
        if (status === "done") {
          pipeline[tid] = pipeline[tid].map((n) =>
            n.status === "active" ? { ...n, status: "done" } : n
          );
        }
        if (status === "failed") {
          pipeline[tid] = pipeline[tid].map((n) =>
            n.status === "active" ? { ...n, status: "error" } : n
          );
        }
      }

      // ── agent_handoff — advance to next pipeline node ─────────────────────
      if (e.event === "agent_handoff") {
        const toAgent = (e as any).to_agent as string;
        pipeline[tid] = pipeline[tid].map((n) =>
          n.status === "active" ? { ...n, status: "done" } : n
        );
        pipeline[tid] = setPipelineNode(pipeline[tid], toAgent, "active");
      }

      // ── screenshot_captured ────────────────────────────────────────────────
      if (e.event === "screenshot_captured") {
        shots[tid] = [...(shots[tid] || []), (e as any).image].slice(-20);
      }

      // ── task_completed ─────────────────────────────────────────────────────
      if (e.event === "task_completed" && task) {
        task.status = "done";
        task.result = (e as any).result as Task["result"];
      }

      // ── agent_action step counter ──────────────────────────────────────────
      if (e.event === "agent_action" && task) {
        task.current_step = (e as any).iteration;
      }

      return {
        tasks: task ? { ...s.tasks, [tid]: task } : s.tasks,
        screenshots: shots,
        pipeline,
      };
    });
  },
}));
