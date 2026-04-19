import { Task, TaskStatus } from "@/lib/types";

const STAGES: { key: TaskStatus | string; label: string }[] = [
  { key: "pending",    label: "Queued"     },
  { key: "planning",   label: "Planning"   },
  { key: "executing",  label: "Executing"  },
  { key: "extracting", label: "Extracting" },
  { key: "done",       label: "Done"       },
];

const STAGE_IDX: Record<string, number> = Object.fromEntries(
  STAGES.map((s, i) => [s.key, i])
);

const TERMINAL = new Set(["done", "failed", "cancelled", "paused"]);

interface Props {
  task: Task;
  currentFile?: string;
}

export function TaskProgress({ task, currentFile }: Props) {
  const isFailed   = task.status === "failed" || task.status === "cancelled";
  const isActive   = !TERMINAL.has(task.status);
  const stageIdx   = STAGE_IDX[task.status] ?? (isFailed ? 1 : 0); // show progress up to where it failed

  const pct = isFailed
    ? 100  // fill bar fully red on failure
    : task.total_steps > 0
    ? Math.round((task.current_step / task.total_steps) * 100)
    : Math.round((stageIdx / (STAGES.length - 1)) * 100);

  return (
    <div className="space-y-2">
      {/* Stage pills */}
      <div className="flex items-center gap-1 flex-wrap">
        {STAGES.map((stage, i) => {
          const isDone    = i < stageIdx;
          const isCurrent = i === stageIdx;
          return (
            <div key={stage.key} className="flex items-center gap-1">
              <span
                className={[
                  "text-[10px] px-2 py-0.5 rounded-full font-medium transition-all",
                  isFailed && isCurrent
                    ? "bg-red-100 text-red-600 dark:bg-red-900/40 dark:text-red-400"
                    : isDone
                    ? "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-400"
                    : isCurrent && isActive
                    ? "bg-primary/10 text-primary ring-1 ring-primary/30 animate-pulse"
                    : isCurrent && task.status === "done"
                    ? "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-400"
                    : "bg-muted text-muted-foreground",
                ].join(" ")}
              >
                {isFailed && isCurrent ? "✗ " : isDone ? "✓ " : ""}{stage.label}
              </span>
              {i < STAGES.length - 1 && (
                <span className={`text-[10px] ${isDone ? "text-green-500" : "text-muted-foreground/40"}`}>›</span>
              )}
            </div>
          );
        })}
      </div>

      {/* Progress bar */}
      <div className="space-y-1">
        <div className="flex justify-between text-[10px] text-muted-foreground">
          <span>
            {task.total_steps > 0
              ? `File ${task.current_step} / ${task.total_steps}`
              : task.status}
          </span>
          <span className="font-medium">{isFailed ? "—" : `${pct}%`}</span>
        </div>
        <div className="h-1.5 rounded-full bg-muted overflow-hidden">
          <div
            className={[
              "h-full rounded-full transition-all duration-500",
              isFailed
                ? "bg-red-500"
                : isActive
                ? "bg-gradient-to-r from-primary to-blue-400"
                : task.status === "done"
                ? "bg-green-500"
                : "bg-primary",
            ].join(" ")}
            style={{ width: isFailed ? "100%" : `${Math.max(pct, isActive ? 4 : 0)}%` }}
          />
        </div>
      </div>

      {/* Current file */}
      {currentFile && !isFailed && (
        <p className="text-[10px] text-muted-foreground font-mono truncate">
          ✍ {currentFile}
        </p>
      )}
    </div>
  );
}
