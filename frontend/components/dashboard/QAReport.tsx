"use client";
import { QACheck, QAReport as QAReportType } from "@/lib/types";
import {
  CheckCircle2, AlertTriangle, XCircle,
  Database, Layers, AlignLeft, Copy,
  ClipboardCheck, ShieldCheck, Loader2,
} from "lucide-react";

// ── Helpers ───────────────────────────────────────────────────────────────────

const CHECK_ICON: Record<string, React.ElementType> = {
  volume:       Database,
  schema:       Layers,
  completeness: AlignLeft,
  duplicates:   Copy,
  relevance:    ClipboardCheck,
};

const STATUS_META = {
  pass: { Icon: CheckCircle2, color: "text-green-500", bg: "bg-green-50 dark:bg-green-900/20", label: "Pass" },
  warn: { Icon: AlertTriangle, color: "text-yellow-500", bg: "bg-yellow-50 dark:bg-yellow-900/20", label: "Warn" },
  fail: { Icon: XCircle, color: "text-red-500", bg: "bg-red-50 dark:bg-red-900/20", label: "Fail" },
};

const VERDICT_META = {
  pass: { color: "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-400", label: "✅ QA PASS" },
  warn: { color: "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-400", label: "⚠️ QA WARN" },
  fail: { color: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400", label: "❌ QA FAIL" },
};

// ── Live check row (while QA is running) ──────────────────────────────────────

function CheckRow({ check }: { check: QACheck }) {
  const sm = STATUS_META[check.status];
  const { Icon: StatusIcon } = sm;
  const CheckIcon = CHECK_ICON[check.check] ?? ShieldCheck;

  return (
    <div className={`flex items-start gap-3 px-3 py-2 rounded-lg border border-transparent ${sm.bg}`}>
      <CheckIcon className="w-3.5 h-3.5 text-muted-foreground mt-0.5 shrink-0" />
      <div className="flex-1 min-w-0">
        <span className="text-xs font-medium capitalize">{check.check}</span>
        <p className="text-[11px] text-muted-foreground mt-0.5 leading-snug">{check.details}</p>
      </div>
      <StatusIcon className={`w-3.5 h-3.5 ${sm.color} shrink-0 mt-0.5`} />
    </div>
  );
}

// ── Pending skeleton row ───────────────────────────────────────────────────────

function PendingRow({ name }: { name: string }) {
  return (
    <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-muted/40">
      <div className="w-3.5 h-3.5 rounded bg-muted animate-pulse shrink-0" />
      <span className="text-xs text-muted-foreground capitalize">{name}</span>
      <Loader2 className="w-3 h-3 text-muted-foreground/40 animate-spin ml-auto" />
    </div>
  );
}

// ── Main export ────────────────────────────────────────────────────────────────

const ALL_CHECKS = ["volume", "schema", "completeness", "duplicates", "relevance"];

interface Props {
  checks: QACheck[];
  report?: QAReportType;
  isActive?: boolean;
}

export function QAReport({ checks, report, isActive }: Props) {
  const completedNames = new Set(checks.map((c) => c.check));
  const pendingNames = isActive
    ? ALL_CHECKS.filter((n) => !completedNames.has(n))
    : [];

  const showVerdict = !!report && !isActive;

  if (!isActive && checks.length === 0) {
    return (
      <p className="text-xs text-muted-foreground italic py-4 text-center">
        QA report not available for this task.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {/* Verdict banner */}
      {showVerdict && (
        <div className={`flex items-center justify-between px-3 py-2 rounded-lg text-xs font-semibold ${VERDICT_META[report!.verdict].color}`}>
          <span>{VERDICT_META[report!.verdict].label}</span>
          <span className="font-normal opacity-70">{report!.records_validated} records validated</span>
        </div>
      )}

      {/* Running indicator */}
      {isActive && (
        <div className="flex items-center gap-2 px-3 py-1.5 bg-violet-50 dark:bg-violet-900/20 rounded-lg">
          <Loader2 className="w-3.5 h-3.5 text-violet-500 animate-spin" />
          <span className="text-xs text-violet-600 dark:text-violet-400 font-medium">QA Agent is running…</span>
        </div>
      )}

      {/* Check rows */}
      <div className="space-y-1.5">
        {checks.map((c, i) => <CheckRow key={`${c.check}-${i}`} check={c} />)}
        {pendingNames.map((n) => <PendingRow key={n} name={n} />)}
      </div>

      {/* Issues list */}
      {showVerdict && report!.issues.length > 0 && (
        <div className="space-y-1">
          <p className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wide px-1">Issues</p>
          {report!.issues.map((issue, i) => (
            <p key={i} className="text-[11px] text-muted-foreground px-2 py-1 bg-muted/40 rounded leading-snug">
              • {issue}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
