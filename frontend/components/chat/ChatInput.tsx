"use client";
import { useState, useRef } from "react";
import { Send, Loader2, Paperclip, X, FileText } from "lucide-react";

interface UploadedFile {
  file_id: string;
  filename: string;
  path: string;
  size_bytes: number;
}

interface Props {
  onSend: (text: string, file?: UploadedFile) => Promise<void>;
  loading: boolean;
}

const SUGGESTIONS = [
  "Research the latest AI trends",
  "Scrape prices from a product page",
  "Teach me Python decorators",
  "Quiz me on machine learning",
  "Write a REST API in FastAPI",
  "Create a PRD for a mobile app",
];

export function ChatInput({ onSend, loading }: Props) {
  const [text, setText] = useState("");
  const [uploadedFile, setUploadedFile] = useState<UploadedFile | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const textRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const submit = async () => {
    const t = text.trim();
    if ((!t && !uploadedFile) || loading) return;
    const finalText = t || (uploadedFile ? `Analyze this file: ${uploadedFile.filename}` : "");
    setText("");
    const f = uploadedFile;
    setUploadedFile(null);
    await onSend(finalText, f ?? undefined);
    textRef.current?.focus();
  };

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/upload", { method: "POST", body: fd });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || "Upload failed");
      }
      const data: UploadedFile = await res.json();
      setUploadedFile(data);
      if (!text.trim()) textRef.current?.focus();
    } catch (err: any) {
      setUploadError(err.message || "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes}B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
  };

  return (
    <div className="border-t border-border bg-card/80 backdrop-blur-sm p-3 safe-bottom">
      {/* Uploaded file chip */}
      {uploadedFile && (
        <div className="flex items-center gap-2 mb-2 px-2 py-1.5 bg-primary/10 border border-primary/20 rounded-xl">
          <FileText className="w-4 h-4 text-primary shrink-0" />
          <span className="text-xs font-medium text-primary flex-1 truncate">{uploadedFile.filename}</span>
          <span className="text-[10px] text-muted-foreground">{formatSize(uploadedFile.size_bytes)}</span>
          <button onClick={() => setUploadedFile(null)} className="p-0.5 hover:bg-primary/20 rounded">
            <X className="w-3.5 h-3.5 text-muted-foreground" />
          </button>
        </div>
      )}

      {/* Upload error */}
      {uploadError && (
        <div className="mb-2 px-2 py-1 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg text-xs text-red-600 dark:text-red-400">
          {uploadError}
        </div>
      )}

      {/* Input row */}
      <div className="flex items-end gap-2">
        {/* File upload button */}
        <button
          onClick={() => fileRef.current?.click()}
          disabled={uploading || loading}
          title="Upload a file (PDF, DOCX, TXT…)"
          className="w-9 h-9 flex items-center justify-center rounded-xl border border-border hover:bg-accent disabled:opacity-40 transition-colors shrink-0"
        >
          {uploading
            ? <Loader2 className="w-4 h-4 animate-spin text-muted-foreground" />
            : <Paperclip className="w-4 h-4 text-muted-foreground" />
          }
        </button>
        <input ref={fileRef} type="file" className="hidden" accept=".pdf,.txt,.md,.docx,.doc,.csv,.json" onChange={handleFile} />

        {/* Textarea */}
        <textarea
          ref={textRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); }
          }}
          placeholder="Ask Coco anything… research, scrape, code, teach, plan"
          rows={1}
          style={{ minHeight: 40, maxHeight: 160, resize: "none" }}
          className="flex-1 coco-input bg-background border border-border rounded-xl px-4 py-2.5 text-sm placeholder:text-muted-foreground overflow-y-auto"
          onInput={(e) => {
            const el = e.currentTarget;
            el.style.height = "auto";
            el.style.height = Math.min(el.scrollHeight, 160) + "px";
          }}
        />

        {/* Send button */}
        <button
          onClick={submit}
          disabled={(!text.trim() && !uploadedFile) || loading}
          className="w-9 h-9 flex items-center justify-center rounded-xl coco-gradient text-white disabled:opacity-40 hover:opacity-90 transition-opacity shrink-0"
        >
          {loading
            ? <Loader2 className="w-4 h-4 animate-spin" />
            : <Send className="w-4 h-4" />
          }
        </button>
      </div>

      {/* Suggestion chips — shown when empty */}
      {!text && !uploadedFile && !loading && (
        <div className="flex gap-1.5 mt-2 overflow-x-auto pb-0.5 scrollbar-thin">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              onClick={() => { setText(s); textRef.current?.focus(); }}
              className="text-[11px] text-muted-foreground px-2.5 py-1 rounded-full border border-border hover:border-primary/40 hover:text-primary hover:bg-primary/5 whitespace-nowrap transition-colors shrink-0"
            >
              {s}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
