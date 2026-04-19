"use client";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/layout/Header";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { TaskPanel } from "@/components/dashboard/TaskPanel";
import { useWsStore } from "@/stores/wsStore";
import { useTaskStore } from "@/stores/taskStore";
import { useChatStore } from "@/stores/chatStore";
import { MessageSquare, LayoutDashboard } from "lucide-react";

export default function Home() {
  const { connect, events } = useWsStore();
  const applyTask = useTaskStore((s) => s.applyEvent);
  const applyChat = useChatStore((s) => s.applyEvent);
  const [mobileTab, setMobileTab] = useState<"chat" | "tasks">("chat");
  const processedIdx = useRef(0);

  useEffect(() => { connect(); }, []); // eslint-disable-line

  useEffect(() => {
    const newEvents = events.slice(processedIdx.current);
    processedIdx.current = events.length;
    for (const evt of newEvents) {
      applyTask(evt);
      applyChat(evt);
    }
  }, [events.length]); // eslint-disable-line

  return (
    <div className="h-[100dvh] flex flex-col overflow-hidden bg-background">
      <Header />

      {/* Desktop: side-by-side. Mobile: tabs */}
      <div className="flex-1 overflow-hidden flex">
        {/* ── Desktop layout (md+) ── */}
        <div className="hidden md:flex flex-1 overflow-hidden">
          {/* Chat — 58% */}
          <div className="flex-[58] min-w-0 border-r border-border overflow-hidden">
            <ChatPanel />
          </div>
          {/* Tasks + Memory — 42% */}
          <div className="flex-[42] min-w-0 overflow-hidden">
            <TaskPanel />
          </div>
        </div>

        {/* ── Mobile layout ── */}
        <div className="flex md:hidden flex-1 flex-col overflow-hidden">
          <div className="flex-1 overflow-hidden">
            {mobileTab === "chat" ? <ChatPanel /> : <TaskPanel />}
          </div>

          {/* Mobile tab bar */}
          <div className="flex border-t border-border bg-card shrink-0 safe-bottom">
            <button
              onClick={() => setMobileTab("chat")}
              className={[
                "flex-1 flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-medium transition-colors",
                mobileTab === "chat" ? "text-primary" : "text-muted-foreground",
              ].join(" ")}
            >
              <MessageSquare className="w-4 h-4" />
              Chat
            </button>
            <button
              onClick={() => setMobileTab("tasks")}
              className={[
                "flex-1 flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-medium transition-colors",
                mobileTab === "tasks" ? "text-primary" : "text-muted-foreground",
              ].join(" ")}
            >
              <LayoutDashboard className="w-4 h-4" />
              Dashboard
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
