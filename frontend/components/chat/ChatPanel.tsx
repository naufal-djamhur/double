"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChatMessage } from "./ChatMessage";
import { StreamingBubble } from "./StreamingBubble";
import { ChatInput } from "./ChatInput";
import { CocoAvatar } from "./CocoAvatar";
import { useChatStore } from "@/stores/chatStore";
import { api } from "@/lib/api";

const WELCOME = [
  "I can research any topic, scrape websites, analyze documents, write code, plan products, or just chat.",
  "Upload a PDF, give me a URL, or just ask — I'll figure out what to do.",
  "What can I help you with today?",
];

export function ChatPanel() {
  const { messages, setMessages, addMessage, streaming } = useChatStore();
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();

  const { data } = useQuery({
    queryKey: ["messages"],
    queryFn: api.getMessages,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    staleTime: 60_000,
  });

  useEffect(() => { if (data) setMessages(data); }, [data]); // eslint-disable-line

  // Refetch from DB once a stream finishes so persisted history is up-to-date
  const streamingEntries = Object.values(streaming);
  const prevStreamingCount = useRef(streamingEntries.length);
  useEffect(() => {
    if (prevStreamingCount.current > 0 && streamingEntries.length === 0) {
      queryClient.invalidateQueries({ queryKey: ["messages"] });
    }
    prevStreamingCount.current = streamingEntries.length;
  }, [streamingEntries.length]); // eslint-disable-line

  // Scroll to bottom on new messages. During streaming, use instant scroll via RAF
  // so we don't queue hundreds of smooth-scroll animations.
  const rafRef = useRef<number | null>(null);
  useEffect(() => {
    if (rafRef.current) return;
    rafRef.current = requestAnimationFrame(() => {
      bottomRef.current?.scrollIntoView({ behavior: streamingEntries.length > 0 ? "instant" : "smooth" });
      rafRef.current = null;
    });
  }, [messages.length, streamingEntries.length]); // eslint-disable-line

  const handleSend = async (text: string, file?: { file_id: string; filename: string; path: string }) => {
    if (loading) return;
    setLoading(true);
    addMessage({
      id: `opt-${Date.now()}`,
      role: "user",
      content: text,
      task_id: null,
      created_at: new Date().toISOString(),
    });
    try {
      await api.sendMessage(text, undefined, file?.path, file?.filename);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-background">
      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4 scrollbar-thin">
        {/* Welcome state */}
        {messages.length === 0 && streamingEntries.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center gap-4 py-16">
            <CocoAvatar size="lg" />
            <div>
              <h2 className="text-lg font-bold text-foreground mb-1">Hi, I'm Coco! 👋</h2>
              <div className="space-y-1">
                {WELCOME.map((line, i) => (
                  <p key={i} className="text-sm text-muted-foreground max-w-xs mx-auto">{line}</p>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap gap-2 justify-center max-w-sm">
              {["🔍 Research a topic", "🕷️ Scrape a website", "🎓 Teach me something", "💻 Write some code", "📋 Create a PRD"].map((tag) => (
                <span key={tag} className="text-xs px-3 py-1.5 rounded-full bg-primary/10 text-primary border border-primary/20 font-medium">
                  {tag}
                </span>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => <ChatMessage key={m.id} msg={m} />)}

        {streamingEntries.map((buf) => (
          <StreamingBubble key={buf.task_id} role={buf.role} content={buf.content} />
        ))}

        <div ref={bottomRef} />
      </div>

      <ChatInput onSend={handleSend} loading={loading} />
    </div>
  );
}
