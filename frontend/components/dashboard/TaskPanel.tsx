"use client";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { TaskCard } from "./TaskCard";
import { WorkflowDiagram } from "./WorkflowDiagram";
import { useTaskStore } from "@/stores/taskStore";
import { useWsStore } from "@/stores/wsStore";
import { api } from "@/lib/api";
import { Task } from "@/lib/types";
import { LayoutDashboard, Brain } from "lucide-react";

type Tab = "tasks" | "memory";

export function TaskPanel() {
  const { tasks, setTasks, applyEvent } = useTaskStore();
  const events = useWsStore((s) => s.events);
  const [tab, setTab] = useState<Tab>("tasks");

  const { data } = useQuery({
    queryKey: ["tasks"],
    queryFn: api.getTasks,
    refetchInterval: 3000,
  });

  useEffect(() => { if (data) setTasks(data); }, [data]);

  useEffect(() => {
    const last = events[events.length - 1];
    if (last) applyEvent(last);
  }, [events.length]);

  const sorted = Object.values(tasks).sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  );

  return (
    <div className="flex flex-col h-full bg-background">
      {/* Tab header */}
      <div className="px-2 py-1.5 border-b border-border bg-card flex items-center gap-1">
        <button
          onClick={() => setTab("tasks")}
          className={[
            "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all",
            tab === "tasks"
              ? "bg-primary/10 text-primary"
              : "text-muted-foreground hover:text-foreground hover:bg-accent",
          ].join(" ")}
        >
          <LayoutDashboard className="w-3.5 h-3.5" />
          Tasks
          {sorted.length > 0 && (
            <span className="text-[10px] font-mono bg-primary/20 px-1.5 py-0.5 rounded-full">
              {sorted.length}
            </span>
          )}
        </button>
        <button
          onClick={() => setTab("memory")}
          className={[
            "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all",
            tab === "memory"
              ? "bg-primary/10 text-primary"
              : "text-muted-foreground hover:text-foreground hover:bg-accent",
          ].join(" ")}
        >
          <Brain className="w-3.5 h-3.5" />
          Memory
        </button>
      </div>

      {/* Tab content */}
      <div className="flex-1 overflow-y-auto p-3 space-y-2 scrollbar-thin">
        {tab === "tasks" && (
          <>
            {sorted.length === 0 && (
              <div className="text-center text-muted-foreground text-sm py-12">
                <p>No tasks yet.</p>
                <p className="text-xs mt-1">Send a message to create one.</p>
              </div>
            )}
            {sorted.map((t) => <TaskCard key={t.id} task={t} />)}
          </>
        )}
        {tab === "memory" && <WorkflowDiagram />}
      </div>
    </div>
  );
}
