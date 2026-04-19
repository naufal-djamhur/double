"use client";
import { useState } from "react";

export function ScreenshotGallery({ shots }: { shots: string[] }) {
  const [expanded, setExpanded] = useState<string | null>(null);

  if (!shots.length) return <p className="text-xs text-muted-foreground">No screenshots yet.</p>;

  return (
    <>
      <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-thin">
        {shots.map((b64, i) => (
          <img
            key={i}
            src={`data:image/jpeg;base64,${b64}`}
            className="h-16 w-24 object-cover rounded border border-border cursor-pointer hover:opacity-80 shrink-0"
            onClick={() => setExpanded(b64)}
            alt={`Step ${i + 1}`}
          />
        ))}
      </div>
      {expanded && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center z-50" onClick={() => setExpanded(null)}>
          <img src={`data:image/jpeg;base64,${expanded}`} className="max-w-5xl max-h-screen rounded shadow-2xl" alt="Screenshot" />
        </div>
      )}
    </>
  );
}
