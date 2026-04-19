import { CocoAvatar } from "./CocoAvatar";

const COLORS: Record<string, string> = {
  user:     "bg-primary/10 text-primary",
  coco:     "bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300",
  pm:       "bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300",
  coding:   "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300",
  scraping: "bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300",
  qa:       "bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300",
  system:   "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-300",
};

const LABELS: Record<string, string> = {
  user: "You",
  coco: "Coco",
  pm: "Coco",
  coding: "Coco",
  scraping: "Coco",
  qa: "Coco",
  system: "System",
};

const COCO_ROLES = new Set(["coco", "pm", "coding", "scraping", "qa"]);

export function AgentBadge({ role }: { role: string }) {
  const label = LABELS[role] ?? role;
  const isCoco = COCO_ROLES.has(role);

  if (isCoco) {
    return (
      <span className="flex items-center gap-1">
        <CocoAvatar size="xs" />
        <span className="text-xs font-semibold text-primary">{label}</span>
      </span>
    );
  }

  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${COLORS[role] ?? COLORS.system}`}>
      {label}
    </span>
  );
}
