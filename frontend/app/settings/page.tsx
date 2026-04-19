"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { ArrowLeft, Save } from "lucide-react";

export default function SettingsPage() {
  const [status, setStatus] = useState<{ model: string; vram: Record<string, number> } | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => { api.getAgentStatus().then(setStatus).catch(() => {}); }, []);

  const save = () => { setSaved(true); setTimeout(() => setSaved(false), 2000); };

  return (
    <div className="min-h-screen bg-background">
      <div className="max-w-2xl mx-auto p-6">
        <div className="flex items-center gap-3 mb-6">
          <Link href="/" className="p-2 hover:bg-accent rounded-lg"><ArrowLeft className="w-4 h-4" /></Link>
          <h1 className="text-xl font-semibold">Settings</h1>
        </div>

        <div className="space-y-6">
          <section className="border border-border rounded-xl p-4 space-y-3">
            <h2 className="font-medium text-sm">Ollama</h2>
            <label className="block text-xs text-muted-foreground">Base URL</label>
            <input defaultValue="http://localhost:11434" className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-card" />
            <label className="block text-xs text-muted-foreground mt-2">Model</label>
            <input defaultValue={status?.model ?? "qwen2.5-coder:7b"} className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-card" />
          </section>

          {status?.vram && status.vram.total_mb > 0 && (
            <section className="border border-border rounded-xl p-4">
              <h2 className="font-medium text-sm mb-2">VRAM</h2>
              <div className="text-xs text-muted-foreground">
                Used: {status.vram.used_mb} MB / {status.vram.total_mb} MB
              </div>
              <div className="h-2 rounded-full bg-muted mt-2 overflow-hidden">
                <div className="h-full bg-primary rounded-full" style={{ width: `${(status.vram.used_mb/status.vram.total_mb)*100}%` }} />
              </div>
            </section>
          )}

          <section className="border border-border rounded-xl p-4 space-y-3">
            <h2 className="font-medium text-sm">Anti-bot</h2>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input type="checkbox" defaultChecked className="rounded" /> Humanize delays
            </label>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input type="checkbox" defaultChecked className="rounded" /> User agent rotation
            </label>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <input type="checkbox" className="rounded" /> Respect robots.txt
            </label>
            <label className="block text-xs text-muted-foreground mt-2">Proxy URL (optional)</label>
            <input placeholder="http://user:pass@proxy:port" className="w-full border border-border rounded-lg px-3 py-2 text-sm bg-card" />
          </section>

          <button onClick={save} className="flex items-center gap-2 px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm">
            <Save className="w-4 h-4" />
            {saved ? "Saved!" : "Save Settings"}
          </button>
        </div>
      </div>
    </div>
  );
}
