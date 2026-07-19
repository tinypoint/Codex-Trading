import { useState } from "react";
import { Check, FilePenLine, Loader2, ShieldAlert, Terminal, X } from "lucide-react";
import type { ApprovalDecision, ApprovalResolution, PendingApproval } from "@/lib/api";

interface Props {
  approval: PendingApproval;
  resolution?: ApprovalResolution;
  onDecision: (approvalId: string, decision: ApprovalDecision) => Promise<void>;
}

export function ApprovalCard({ approval, resolution, onDecision }: Props) {
  const [submitting, setSubmitting] = useState<ApprovalDecision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const details = approval.details;
  const settled = resolution != null;

  const decide = async (decision: ApprovalDecision) => {
    setSubmitting(decision);
    setError(null);
    try {
      await onDecision(approval.approval_id, decision);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Approval decision failed");
    } finally {
      setSubmitting(null);
    }
  };

  return (
    <section
      className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 shadow-sm"
      aria-label="Codex approval request"
    >
      <div className="flex items-start gap-3">
        <div className="rounded-lg bg-amber-500/10 p-2 text-amber-600 dark:text-amber-400">
          {approval.kind === "command" ? <Terminal className="h-4 w-4" /> : <FilePenLine className="h-4 w-4" />}
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <ShieldAlert className="h-4 w-4 text-amber-600 dark:text-amber-400" />
              {approval.kind === "command" ? "Run command?" : "Apply file changes?"}
            </div>
            {resolution && (
              <span className="rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize text-muted-foreground">
                {resolution}
              </span>
            )}
          </div>
          {details.reason && <p className="text-xs leading-relaxed text-muted-foreground">{details.reason}</p>}
          {details.command && (
            <pre className="max-h-40 overflow-auto rounded-lg border bg-background/80 p-3 font-mono text-xs whitespace-pre-wrap break-all">
              {details.command}
            </pre>
          )}
          {details.cwd && <p className="font-mono text-[11px] text-muted-foreground">cwd: {details.cwd}</p>}
          {details.files && details.files.length > 0 && (
            <ul className="space-y-1 rounded-lg border bg-background/60 p-2 font-mono text-xs">
              {details.files.map((file) => <li key={file} className="break-all">{file}</li>)}
            </ul>
          )}
          {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
          {!settled && (
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                disabled={submitting != null}
                onClick={() => void decide("decline")}
                className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:bg-muted disabled:opacity-40"
              >
                {submitting === "decline" ? <Loader2 className="h-3 w-3 animate-spin" /> : <X className="h-3 w-3" />}
                Decline
              </button>
              <button
                type="button"
                disabled={submitting != null}
                onClick={() => void decide("accept")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground disabled:opacity-40"
              >
                {submitting === "accept" ? <Loader2 className="h-3 w-3 animate-spin" /> : <Check className="h-3 w-3" />}
                Accept
              </button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
