"use client";
import { useEffect } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useTaskStore } from "@/stores/taskStore";
import { api } from "@/lib/api";
import { ArrowLeft, Download } from "lucide-react";
import { fmtDateTime } from "@/lib/tz";

const STATUS_BADGE: Record<string, string> = {
  pending: "text-yellow-600", planning: "text-blue-600", executing: "text-indigo-600",
  done: "text-green-600", failed: "text-red-600", cancelled: "text-gray-400",
};

export default function HistoryPage() {
  const { tasks, setTasks } = useTaskStore();
  const { data } = useQuery({ queryKey: ["tasks"], queryFn: api.getTasks, refetchInterval: 5000 });
  useEffect(() => { if (data) setTasks(data); }, [data]);

  const sorted = Object.values(tasks).sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  );

  return (
    <div className="min-h-screen bg-background">
      <div className="max-w-4xl mx-auto p-6">
        <div className="flex items-center gap-3 mb-6">
          <Link href="/" className="p-2 hover:bg-accent rounded-lg"><ArrowLeft className="w-4 h-4" /></Link>
          <h1 className="text-xl font-semibold">Task History</h1>
          <span className="text-sm text-muted-foreground">{sorted.length} tasks</span>
        </div>

        <div className="space-y-2">
          {sorted.map((t) => (
            <div key={t.id} className="border border-border rounded-xl bg-card px-4 py-3 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className={`text-xs font-medium capitalize ${STATUS_BADGE[t.status] ?? ""}`}>{t.status}</span>
                  <span className="text-xs text-muted-foreground uppercase">{t.agent_type}</span>
                </div>
                <p className="text-sm font-medium truncate mt-0.5">{t.title}</p>
                <p className="text-xs text-muted-foreground">
                  {fmtDateTime(t.created_at)} · {t.token_usage} tokens
                </p>
              </div>
              {t.status === "done" && (
                <button
                  onClick={async () => {
                    const res = await api.downloadResults(t.id, "json");
                    const b = await res.blob();
                    const a = document.createElement("a");
                    a.href = URL.createObjectURL(b); a.download = `${t.id}.json`; a.click();
                  }}
                  className="p-2 hover:bg-accent rounded-lg"
                >
                  <Download className="w-4 h-4 text-muted-foreground" />
                </button>
              )}
            </div>
          ))}
          {sorted.length === 0 && <p className="text-center text-muted-foreground py-12">No tasks yet.</p>}
        </div>
      </div>
    </div>
  );
}
