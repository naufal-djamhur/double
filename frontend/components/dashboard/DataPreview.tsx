"use client";
import { useState } from "react";
import { Table, Code, Copy, Check } from "lucide-react";

function useCopy(text: string) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };
  return { copied, copy };
}

export function DataPreview({ data }: { data: Record<string, unknown> | null }) {
  const [mode, setMode] = useState<"table" | "json">("table");
  const jsonText = JSON.stringify(data, null, 2);
  const { copied, copy } = useCopy(jsonText);

  if (!data) return <p className="text-xs text-muted-foreground py-4 text-center">No results yet.</p>;

  const records: Record<string, unknown>[] =
    Array.isArray((data as any).records) ? (data as any).records :
    Array.isArray((data as any).items)   ? (data as any).items   :
    Array.isArray(data)                  ? data as any            :
    [data];

  const keys = records[0] ? Object.keys(records[0]) : [];

  return (
    <div className="space-y-2">
      {/* Toolbar */}
      <div className="flex items-center gap-2">
        <button
          onClick={() => setMode("table")}
          className={`flex items-center gap-1 text-xs px-2 py-1 rounded-lg border transition-colors ${
            mode === "table" ? "bg-primary text-primary-foreground border-primary" : "bg-muted border-transparent"
          }`}
        >
          <Table className="w-3 h-3" /> Table
        </button>
        <button
          onClick={() => setMode("json")}
          className={`flex items-center gap-1 text-xs px-2 py-1 rounded-lg border transition-colors ${
            mode === "json" ? "bg-primary text-primary-foreground border-primary" : "bg-muted border-transparent"
          }`}
        >
          <Code className="w-3 h-3" /> JSON
        </button>

        <span className="text-xs text-muted-foreground ml-1">
          {records.length} record{records.length !== 1 ? "s" : ""}
        </span>

        {/* Copy JSON */}
        <button
          onClick={copy}
          className={`ml-auto flex items-center gap-1 text-xs px-2 py-1 rounded-lg border transition-colors ${
            copied ? "border-green-400 text-green-600 bg-green-50 dark:bg-green-900/20" : "bg-muted border-transparent text-muted-foreground hover:bg-accent"
          }`}
        >
          {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
          {copied ? "Copied!" : "Copy JSON"}
        </button>
      </div>

      {/* Content */}
      {mode === "json" ? (
        <pre className="text-[10px] bg-muted p-3 rounded-lg overflow-auto max-h-56 scrollbar-thin font-mono leading-relaxed">
          {jsonText}
        </pre>
      ) : keys.length > 0 ? (
        <div className="overflow-auto max-h-56 scrollbar-thin rounded-lg border border-border">
          <table className="w-full text-xs border-collapse">
            <thead className="sticky top-0 bg-muted">
              <tr>
                {keys.map((k) => (
                  <th key={k} className="text-left px-3 py-1.5 border-b border-border text-muted-foreground font-medium whitespace-nowrap">
                    {k}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {records.slice(0, 100).map((row, i) => (
                <tr key={i} className="hover:bg-accent/50 transition-colors">
                  {keys.map((k) => (
                    <td key={k} className="px-3 py-1.5 border-b border-border/50 truncate max-w-[160px]" title={String(row[k] ?? "")}>
                      {String(row[k] ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {records.length > 100 && (
            <p className="text-center text-xs text-muted-foreground py-2">
              Showing 100 of {records.length} records
            </p>
          )}
        </div>
      ) : (
        <pre className="text-[10px] bg-muted p-3 rounded-lg overflow-auto max-h-56 scrollbar-thin font-mono">
          {jsonText}
        </pre>
      )}
    </div>
  );
}
