export type AgentType = "pm" | "coding" | "scraping" | "reasoning" | "qa" | "coco" | "auto";

export type TaskStatus =
  | "pending" | "planning" | "executing" | "extracting"
  | "paginating" | "validating" | "done" | "failed" | "paused" | "cancelled";

export interface AgentStep {
  id: string;
  iteration: number;
  thought: string | null;
  action: { tool: string; parameters: Record<string, unknown> } | null;
  observation: string | null;
  screenshot: string | null;
  created_at: string;
}

export interface Task {
  id: string;
  title: string;
  goal: string;
  agent_type: AgentType;
  status: TaskStatus;
  result: Record<string, unknown> | null;
  error: string | null;
  current_step: number;
  total_steps: number;
  token_usage: number;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  steps: AgentStep[];
}

export interface ChatMessage {
  id: string;
  role: string;
  content: string;
  task_id: string | null;
  created_at: string;
}

// ── QA types ──────────────────────────────────────────────────────────────────

export interface QACheck {
  check: string;
  status: "pass" | "warn" | "fail";
  details: string;
}

export interface QAReport {
  verdict: "pass" | "warn" | "fail";
  checks: QACheck[];
  issues: string[];
  records_validated: number;
}

// ── Pipeline state per task ────────────────────────────────────────────────────

export type AgentNodeStatus = "idle" | "active" | "done" | "error";

export interface PipelineNode {
  agent: string;
  status: AgentNodeStatus;
  detail?: string;
}

// ── WebSocket events ───────────────────────────────────────────────────────────

export type WSEvent =
  | { event: "task_status_changed"; task_id: string; status: TaskStatus; [k: string]: unknown }
  | { event: "agent_thinking"; task_id: string; thought: string; iteration: number }
  | { event: "agent_action"; task_id: string; action: AgentStep["action"]; iteration: number }
  | { event: "agent_observation"; task_id: string; observation: string; iteration: number }
  | { event: "screenshot_captured"; task_id: string; image: string; iteration?: number }
  | { event: "data_extracted"; task_id: string; data: unknown }
  | { event: "agent_message"; task_id: string; role: string; content: string }
  | { event: "agent_stream_token"; task_id: string; role: string; token: string }
  | { event: "agent_stream_done"; task_id: string; role: string; content: string }
  | { event: "error_occurred"; task_id: string; type: string; message: string }
  | { event: "task_completed"; task_id: string; result: unknown }
  | { event: "agent_handoff"; task_id: string; from_agent: string; to_agent: string; records_count: number }
  | { event: "gateway_route"; task_id: string; agents: string[]; is_multi: boolean };
