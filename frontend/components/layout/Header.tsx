"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useWsStore } from "@/stores/wsStore";
import { CocoAvatar } from "@/components/chat/CocoAvatar";
import { Settings, History, Sun, Moon, Wifi, WifiOff } from "lucide-react";

export function Header() {
  const connected = useWsStore((s) => s.connected);
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const stored = localStorage.getItem("theme");
    if (stored === "dark" || (!stored && window.matchMedia("(prefers-color-scheme: dark)").matches)) {
      document.documentElement.classList.add("dark");
      setDark(true);
    }
  }, []);

  const toggleTheme = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("theme", next ? "dark" : "light");
  };

  return (
    <header className="h-14 border-b border-border bg-card/80 backdrop-blur-xl flex items-center px-4 md:px-6 gap-3 shrink-0 z-50 relative">
      {/* Subtle gradient line along the bottom */}
      <div className="absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-primary/30 to-transparent" />

      {/* Logo + name + status */}
      <Link href="/" className="flex items-center gap-2.5 group">
        <CocoAvatar size="sm" className="transition-transform duration-200 group-hover:scale-110" />
        <div className="leading-none">
          <span className="font-bold text-sm bg-gradient-to-r from-purple-500 to-pink-500 bg-clip-text text-transparent">
            Coco
          </span>
          <div className="flex items-center gap-1.5 mt-0.5">
            <div className="relative flex items-center">
              <div
                className={`w-1.5 h-1.5 rounded-full transition-colors ${
                  connected ? "bg-emerald-500" : "bg-red-400"
                }`}
              />
              {connected && (
                <div className="absolute inset-0 w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping opacity-40" />
              )}
            </div>
            <span
              className={`text-[10px] font-medium tracking-wide uppercase ${
                connected
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-red-500 dark:text-red-400"
              }`}
            >
              {connected ? "online" : "offline"}
            </span>
          </div>
        </div>
      </Link>

      {/* Spacer */}
      <div className="flex-1" />

      {/* Right nav actions */}
      <nav className="flex items-center gap-0.5">
        <Link
          href="/history"
          className="nav-btn group"
          title="History"
        >
          <History className="w-4 h-4" />
          <span className="hidden sm:inline text-xs">History</span>
        </Link>
        <Link
          href="/settings"
          className="nav-btn group"
          title="Settings"
        >
          <Settings className="w-4 h-4 group-hover:rotate-90 transition-transform duration-300" />
          <span className="hidden sm:inline text-xs">Settings</span>
        </Link>

        {/* Divider */}
        <div className="w-px h-5 bg-border mx-1 hidden sm:block" />

        {/* Connection indicator pill */}
        <div
          className={`hidden sm:flex items-center gap-1.5 text-[10px] font-medium px-2.5 py-1 rounded-full transition-all ${
            connected
              ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20"
              : "bg-red-500/10 text-red-500 dark:text-red-400 border border-red-500/20"
          }`}
          title={connected ? "Connected to backend" : "Disconnected"}
        >
          {connected ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
          {connected ? "Connected" : "Disconnected"}
        </div>

        {/* Theme toggle */}
        <button
          onClick={toggleTheme}
          className="nav-btn"
          title={dark ? "Switch to light mode" : "Switch to dark mode"}
        >
          <div className="relative w-4 h-4">
            <Sun
              className={`absolute inset-0 w-4 h-4 transition-all duration-300 ${
                dark ? "rotate-0 scale-100 opacity-100" : "-rotate-90 scale-0 opacity-0"
              }`}
            />
            <Moon
              className={`absolute inset-0 w-4 h-4 transition-all duration-300 ${
                dark ? "rotate-90 scale-0 opacity-0" : "rotate-0 scale-100 opacity-100"
              }`}
            />
          </div>
        </button>
      </nav>
    </header>
  );
}
