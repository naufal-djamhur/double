"use client";
import { useState, useRef, useCallback } from "react";

interface Props {
  left: React.ReactNode;
  right: React.ReactNode;
}

export function SplitView({ left, right }: Props) {
  const [leftPct, setLeftPct] = useState(42);
  const dragging = useRef(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const onMouseDown = useCallback(() => { dragging.current = true; }, []);
  const onMouseUp = useCallback(() => { dragging.current = false; }, []);
  const onMouseMove = useCallback((e: React.MouseEvent) => {
    if (!dragging.current || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const pct = ((e.clientX - rect.left) / rect.width) * 100;
    setLeftPct(Math.max(25, Math.min(75, pct)));
  }, []);

  return (
    <div
      ref={containerRef}
      className="flex flex-1 overflow-hidden select-none"
      onMouseMove={onMouseMove}
      onMouseUp={onMouseUp}
    >
      <div style={{ width: `${leftPct}%` }} className="flex flex-col overflow-hidden">
        {left}
      </div>
      <div
        className="w-1 cursor-col-resize bg-border hover:bg-primary/40 transition-colors shrink-0"
        onMouseDown={onMouseDown}
      />
      <div style={{ width: `${100 - leftPct}%` }} className="flex flex-col overflow-hidden">
        {right}
      </div>
    </div>
  );
}
