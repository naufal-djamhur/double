"use client";
import { useEffect } from "react";
import { useWsStore } from "@/stores/wsStore";
import { useTaskStore } from "@/stores/taskStore";
import { useChatStore } from "@/stores/chatStore";

export function useWebSocket() {
  const { connect, disconnect, connected } = useWsStore();
  const applyTask = useTaskStore((s) => s.applyEvent);
  const applyChat = useChatStore((s) => s.applyEvent);
  const addEvent = useWsStore((s) => s.addEvent);

  useEffect(() => {
    connect();
    return () => disconnect();
  }, []);

  // Subscribe to events and fan out to stores
  useEffect(() => {
    const store = useWsStore.getState();
    const prev = store.ws;
    if (!prev) return;

    const originalOnMessage = prev.onmessage;
    prev.onmessage = (e) => {
      originalOnMessage?.call(prev, e);
      try {
        const event = JSON.parse(e.data);
        applyTask(event);
        applyChat(event);
      } catch {}
    };
  }, [connected]);

  return { connected };
}
