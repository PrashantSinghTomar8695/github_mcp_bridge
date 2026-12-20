import { Check, Copy } from "lucide-react";
import { useState } from "react";

interface UnifiedDiffViewerProps {
  diff: string;
  emptyLabel?: string;
  maxHeightClass?: string;
}

export function UnifiedDiffViewer({
  diff,
  emptyLabel = "No textual changes detected.",
  maxHeightClass = "max-h-96",
}: UnifiedDiffViewerProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(diff);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard may be unavailable in test jsdom
    }
  };

  if (!diff || !diff.trim()) {
    return (
      <div className="rounded-lg border border-dashed border-[var(--border-subtle)] bg-[var(--bg-elevated)]/50 p-4 text-center text-xs text-[var(--text-muted)]">
        {emptyLabel}
      </div>
    );
  }

  const lines = diff.split("\n");

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
      <div className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5">
        <span className="font-mono-code text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
          Unified Diff ({lines.length} lines)
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)]"
        >
          {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className={`font-mono-code overflow-auto p-3 text-xs leading-5 ${maxHeightClass}`}>
        {lines.map((line, i) => {
          let cls = "text-[var(--text-secondary)]";
          if (line.startsWith("+++") || line.startsWith("---")) {
            cls = "font-semibold text-[var(--text-primary)]";
          } else if (line.startsWith("@@")) {
            cls = "bg-cyan-500/10 text-cyan-600 dark:text-cyan-300";
          } else if (line.startsWith("+")) {
            cls = "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300";
          } else if (line.startsWith("-")) {
            cls = "bg-rose-500/12 text-rose-700 dark:text-rose-300";
          }
          return (
            <div key={i} className={`whitespace-pre px-1.5 ${cls}`}>
              {line || " "}
            </div>
          );
        })}
      </pre>
    </div>
  );
}
