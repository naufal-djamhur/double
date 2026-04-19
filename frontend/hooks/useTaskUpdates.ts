"use client";
import { useEffect } from "react";
import { useWsStore } from "@/stores/wsStore";
import { useTaskStore } from "@/stores/taskStore";
import { WSEvent } from "@/lib/types";

export function useTaskUpdates(taskId: string) {
  const events = useWsStore((s) => s.events.filter((e) => e.task_id === taskId));
  const task = useTaskStore((s) => s.tasks[taskId]);
  const screenshots = useTaskStore((s) => s.screenshots[taskId] || []);
  const applyEvent = useTaskStore((s) => s.applyEvent);

  useEffect(() => {
    const latest = events[events.length - 1];
    if (latest) applyEvent(latest);
  }, [events.length]);

  return { task, screenshots, events };
}
