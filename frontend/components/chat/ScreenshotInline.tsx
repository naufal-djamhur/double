"use client";
import { useState } from "react";

export function ScreenshotInline({ b64 }: { b64: string }) {
  const [expanded, setExpanded] = useState(false);
  const src = `data:image/jpeg;base64,${b64}`;

  return (
    <div className="mt-2">
      <img
        src={src}
        onClick={() => setExpanded(true)}
        className="h-20 rounded border border-border cursor-pointer hover:opacity-80 transition-opacity object-cover"
        alt="Browser screenshot"
      />
      {expanded && (
        <div
          className="fixed inset-0 bg-black/70 flex items-center justify-center z-50"
          onClick={() => setExpanded(false)}
        >
          <img src={src} className="max-w-4xl max-h-screen rounded shadow-2xl" alt="Screenshot" />
        </div>
      )}
    </div>
  );
}
