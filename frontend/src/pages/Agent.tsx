import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ArrowDown, Download, Loader2, Send, Square } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AgentAvatar } from "@/components/chat/AgentAvatar";
import { ApprovalCard } from "@/components/chat/ApprovalCard";
import { ConversationTimeline } from "@/components/chat/ConversationTimeline";
import { MessageBubble } from "@/components/chat/MessageBubble";
import { ThinkingTimeline } from "@/components/chat/ThinkingTimeline";
import { ToolProgressIndicator } from "@/components/chat/ToolProgressIndicator";
import { WelcomeScreen } from "@/components/chat/WelcomeScreen";
import { useSSE } from "@/hooks/useSSE";
import {
  api,
  type ApprovalDecision,
  type ApprovalResolution,
  type PendingApproval,
} from "@/lib/api";
import { isReportWorthyRun } from "@/lib/runReports";
import { useAgentStore } from "@/stores/agent";
import type { AgentMessage, ToolCallEntry } from "@/types/agent";

type ApprovalView = PendingApproval & { resolution?: ApprovalResolution };
type MessageGroup =
  | { kind: "single"; message: AgentMessage }
  | { kind: "timeline"; messages: AgentMessage[] };

const store = () => useAgentStore.getState();

function groupMessages(messages: AgentMessage[]): MessageGroup[] {
  const groups: MessageGroup[] = [];
  let timeline: AgentMessage[] = [];
  const flush = () => {
    if (timeline.length) groups.push({ kind: "timeline", messages: timeline });
    timeline = [];
  };
  for (const message of messages) {
    if (["thinking", "tool_call", "tool_result", "compact"].includes(message.type)) {
      timeline.push(message);
    } else {
      flush();
      groups.push({ kind: "single", message });
    }
  }
  flush();
  return groups;
}

async function historyMessages(sessionId: string): Promise<AgentMessage[]> {
  const messages = await api.getSessionMessages(sessionId);
  const result: AgentMessage[] = [];
  for (const message of messages) {
    const timestamp = new Date(message.created_at).getTime();
    if (message.role === "user") {
      result.push({ id: message.message_id, type: "user", content: message.content, timestamp });
      continue;
    }
    const metadata = message.metadata ?? {};
    const runId = typeof metadata.run_id === "string" ? metadata.run_id : undefined;
    if (message.content) {
      result.push({ id: `${message.message_id}-answer`, type: "answer", content: message.content, timestamp });
    }
    if (!runId) continue;
    let metrics = metadata.metrics as Record<string, number> | undefined;
    let equityCurve: Array<{ time: string; equity: number }> | undefined;
    let show = Boolean(metrics && Object.keys(metrics).length);
    try {
      const run = await api.getRun(runId);
      if (isReportWorthyRun(run)) {
        metrics = run.metrics;
        equityCurve = run.equity_curve?.map((point) => ({ time: point.time, equity: Number(point.equity) }));
        show = true;
      }
    } catch {
      show = true;
    }
    if (show) {
      result.push({
        id: `${message.message_id}-run`,
        type: "run_complete",
        content: "",
        runId,
        metrics,
        equityCurve,
        timestamp: timestamp + 1,
      });
    }
  }
  return result;
}

export function Agent() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [input, setInput] = useState("");
  const [reasoning, setReasoning] = useState(false);
  const [approvals, setApprovals] = useState<ApprovalView[]>([]);
  const [showScroll, setShowScroll] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const connectedSessionRef = useRef<string | null>(null);
  const progressRef = useRef<Map<string, NonNullable<ToolCallEntry["progress"]>>>(new Map());
  const progressFrameRef = useRef(0);
  const generationRef = useRef(0);
  const composingRef = useRef(false);
  const messages = useAgentStore((state) => state.messages);
  const streamingText = useAgentStore((state) => state.streamingText);
  const status = useAgentStore((state) => state.status);
  const sessionId = useAgentStore((state) => state.sessionId);
  const sessionLoading = useAgentStore((state) => state.sessionLoading);
  const toolCalls = useAgentStore((state) => state.toolCalls);
  const { connect, disconnect, onStatusChange } = useSSE();
  const urlSessionId = searchParams.get("session");

  const forceBottom = useCallback(() => {
    setShowScroll(false);
    requestAnimationFrame(() => {
      if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
    });
  }, []);

  const smartBottom = useCallback(() => {
    const element = listRef.current;
    if (!element) return;
    if (element.scrollHeight - element.scrollTop - element.clientHeight > 120) {
      setShowScroll(true);
      return;
    }
    requestAnimationFrame(() => {
      element.scrollTop = element.scrollHeight;
    });
  }, []);

  const loadApprovals = useCallback(async (target: string) => {
    try {
      const pending = await api.listApprovals(target);
      if (store().sessionId !== target) return;
      setApprovals((current) => [
        ...current.filter((item) => item.resolution),
        ...pending,
      ]);
    } catch {
      // Approval restoration is fail-closed: no synthetic approval is created.
    }
  }, []);

  const loadHistory = useCallback(async (target: string) => {
    const generation = ++generationRef.current;
    store().setSessionLoading(true);
    try {
      const loaded = await historyMessages(target);
      if (generation !== generationRef.current || store().sessionId !== target) return;
      store().loadHistory(loaded);
      store().cacheSession(target, loaded);
      forceBottom();
    } catch (error) {
      if (generation === generationRef.current) {
        toast.error(error instanceof Error ? error.message : "Failed to load this thread");
      }
    } finally {
      if (generation === generationRef.current) store().setSessionLoading(false);
    }
  }, [forceBottom]);

  const addCompletedTools = useCallback(() => {
    const current = store();
    for (const tool of current.toolCalls) {
      current.addMessage({
        id: `${tool.id}-call`,
        type: "tool_call",
        content: "",
        tool: tool.tool,
        toolCallId: tool.id,
        args: tool.arguments,
        status: tool.status,
        timestamp: tool.timestamp,
      });
      current.addMessage({
        id: `${tool.id}-result`,
        type: "tool_result",
        content: tool.preview || "",
        tool: tool.tool,
        toolCallId: tool.id,
        status: tool.status,
        elapsed_ms: tool.elapsed_ms,
        timestamp: tool.timestamp + 1,
      });
    }
  }, []);

  const addRunCard = useCallback(async (runId: string) => {
    let metrics: Record<string, number> | undefined;
    let equityCurve: Array<{ time: string; equity: number }> | undefined;
    let show = false;
    try {
      const run = await api.getRun(runId);
      if (isReportWorthyRun(run)) {
        metrics = run.metrics;
        equityCurve = run.equity_curve?.map((point) => ({ time: point.time, equity: Number(point.equity) }));
        show = true;
      }
    } catch {
      show = true;
    }
    if (show) {
      store().addMessage({
        type: "run_complete",
        content: "",
        runId,
        metrics,
        equityCurve,
        timestamp: Date.now(),
      });
    }
  }, []);

  const setupSSE = useCallback((target: string) => {
    if (connectedSessionRef.current === target) return;
    disconnect();
    connectedSessionRef.current = target;
    void loadApprovals(target);
    connect(api.sseUrl(target, { replay: "active" }), {
      text_delta: (data) => {
        setReasoning(false);
        store().appendDelta(String(data.delta || ""));
        smartBottom();
      },
      reasoning_delta: () => {
        setReasoning(true);
        store().setStatus("streaming");
        smartBottom();
      },
      stream_reset: () => {
        setReasoning(false);
        store().clearStreaming();
        store().setStatus("streaming");
      },
      tool_call: (data) => {
        setReasoning(false);
        const tool = String(data.tool || "tool");
        const id = String(data.id || tool);
        store().addToolCall({
          id,
          tool,
          arguments: (data.arguments as Record<string, string>) ?? {},
          status: "running",
          timestamp: Date.now(),
        });
        smartBottom();
      },
      tool_result: (data) => {
        const tool = String(data.tool || "tool");
        const id = String(data.id || tool);
        progressRef.current.delete(id);
        store().updateToolCall(id, {
          status: data.status === "ok" ? "ok" : "error",
          preview: String(data.preview || ""),
          elapsed_ms: Number(data.elapsed_ms || 0),
          progress: undefined,
        });
      },
      tool_progress: (data) => {
        const tool = String(data.tool || "tool");
        const id = String(data.id || tool);
        const progress: NonNullable<ToolCallEntry["progress"]> = {};
        if (typeof data.message === "string") progress.message = data.message;
        if (typeof data.stage === "string") progress.stage = data.stage;
        if (typeof data.current === "number") progress.current = data.current;
        if (typeof data.total === "number") progress.total = data.total;
        progressRef.current.set(id, progress);
        if (!progressFrameRef.current) {
          progressFrameRef.current = requestAnimationFrame(() => {
            progressFrameRef.current = 0;
            for (const [toolId, value] of progressRef.current) {
              store().updateToolCall(toolId, { progress: value });
            }
            progressRef.current.clear();
          });
        }
      },
      "attempt.created": () => store().setStatus("streaming"),
      "attempt.started": () => store().setStatus("streaming"),
      "attempt.completed": (data) => {
        setReasoning(false);
        addCompletedTools();
        store().clearStreaming();
        const summary = String(data.summary || "");
        if (summary) store().addMessage({ type: "answer", content: summary, timestamp: Date.now() });
        const runId = typeof data.run_id === "string" ? data.run_id : "";
        if (runId) void addRunCard(runId);
        store().setStatus("idle");
        useAgentStore.setState({ toolCalls: [] });
        smartBottom();
      },
      "attempt.failed": (data) => {
        setReasoning(false);
        store().clearStreaming();
        if (String(data.status || "") !== "interrupted") {
          store().addMessage({ type: "error", content: String(data.error || "Turn failed"), timestamp: Date.now() });
        }
        store().setStatus("idle");
        useAgentStore.setState({ toolCalls: [] });
      },
      "approval.requested": (data) => {
        const approval = data as unknown as PendingApproval;
        if (!approval.approval_id || approval.thread_id !== target) return;
        setApprovals((current) => [
          ...current.filter((item) => item.approval_id !== approval.approval_id),
          approval,
        ]);
        smartBottom();
      },
      "approval.resolved": (data) => {
        const approvalId = String(data.approval_id || "");
        const resolution = String(data.status || "") as ApprovalResolution;
        if (!approvalId || !["accept", "decline", "expired"].includes(resolution)) return;
        setApprovals((current) => current.map((item) => (
          item.approval_id === approvalId ? { ...item, resolution } : item
        )));
      },
      reconnect: () => void loadApprovals(target),
      heartbeat: () => {},
    });
  }, [addCompletedTools, addRunCard, connect, disconnect, loadApprovals, smartBottom]);

  useEffect(() => {
    onStatusChange((next) => store().setSseStatus(next));
  }, [onStatusChange]);

  useEffect(() => {
    if (urlSessionId) {
      if (store().sessionId !== urlSessionId) {
        const cached = store().getCachedSession(urlSessionId);
        store().switchSession(urlSessionId, cached);
        setApprovals([]);
      }
      void loadHistory(urlSessionId);
      setupSSE(urlSessionId);
    } else {
      generationRef.current += 1;
      disconnect();
      connectedSessionRef.current = null;
      setApprovals([]);
      store().reset();
    }
    return () => {
      cancelAnimationFrame(progressFrameRef.current);
    };
  }, [disconnect, loadHistory, setupSSE, urlSessionId]);

  useEffect(() => () => {
    disconnect();
    connectedSessionRef.current = null;
  }, [disconnect]);

  const runPrompt = useCallback(async (raw: string) => {
    const prompt = raw.trim();
    if (!prompt) return;
    setInput("");
    let target = store().sessionId;
    try {
      if (!target) {
        const created = await api.createSession(prompt.slice(0, 80));
        target = created.session_id;
        store().switchSession(target, []);
        setSearchParams({ session: target });
        setupSSE(target);
      }
      store().addMessage({ type: "user", content: prompt, timestamp: Date.now() });
      store().clearStreaming();
      store().setStatus("streaming");
      forceBottom();
      if (status === "streaming") await api.steerSession(target, prompt);
      else await api.sendMessage(target, prompt);
    } catch (error) {
      const message = error instanceof Error ? error.message : "Unable to start the turn";
      store().setStatus("idle");
      store().addMessage({ type: "error", content: message, timestamp: Date.now() });
      toast.error(message);
    }
  }, [forceBottom, setSearchParams, setupSSE, status]);

  const decideApproval = useCallback(async (approvalId: string, decision: ApprovalDecision) => {
    const target = store().sessionId;
    if (!target) throw new Error("Thread is unavailable");
    await api.decideApproval(target, approvalId, decision);
    setApprovals((current) => current.map((item) => (
      item.approval_id === approvalId ? { ...item, resolution: decision } : item
    )));
  }, []);

  const cancelTurn = useCallback(async () => {
    const target = store().sessionId;
    if (!target) return;
    try {
      await api.cancelSession(target);
      setReasoning(false);
      store().clearStreaming();
      store().setStatus("idle");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Unable to interrupt the turn");
    }
  }, []);

  const exportChat = useCallback(() => {
    const lines = messages.map((message) => `${message.type === "user" ? "## You" : "## Codex"}\n\n${message.content}`);
    const blob = new Blob([lines.join("\n\n")], { type: "text/markdown" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `codex-trading-${sessionId || "thread"}.md`;
    link.click();
    URL.revokeObjectURL(link.href);
  }, [messages, sessionId]);

  const groups = useMemo(() => groupMessages(messages), [messages]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void runPrompt(input);
  };

  return (
    <div className="relative flex h-full min-h-0 flex-col">
      <div ref={listRef} className="flex-1 overflow-y-auto px-4 py-6" onScroll={() => {
        const element = listRef.current;
        if (element && element.scrollHeight - element.scrollTop - element.clientHeight < 100) setShowScroll(false);
      }}>
        <div className="mx-auto max-w-3xl space-y-5">
          {!sessionLoading && messages.length === 0 && !streamingText ? <WelcomeScreen onExample={(value) => void runPrompt(value)} /> : null}
          {sessionLoading ? <div className="flex justify-center py-20"><Loader2 className="h-5 w-5 animate-spin text-muted-foreground" /></div> : null}
          {groups.map((group, index) => (
            <div key={group.kind === "single" ? group.message.id : `timeline-${index}`} data-msg-idx={index}>
              {group.kind === "timeline" ? (
                <ThinkingTimeline messages={group.messages} isLatest={index === groups.length - 1} />
              ) : (
                <MessageBubble msg={group.message} onRetry={(message) => void runPrompt(message.content)} />
              )}
            </div>
          ))}
          {approvals.map((approval) => (
            <ApprovalCard key={approval.approval_id} approval={approval} resolution={approval.resolution} onDecision={decideApproval} />
          ))}
          {status === "streaming" ? (
            <div className="flex gap-3">
              <AgentAvatar />
              <div className="min-w-0 flex-1 space-y-2">
                {streamingText ? <MessageBubble msg={{ id: "stream", type: "answer", content: streamingText, timestamp: 0 }} /> : null}
                <ToolProgressIndicator toolCalls={toolCalls} />
                {!streamingText && toolCalls.every((tool) => tool.status !== "running") ? (
                  <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" />{reasoning ? "Codex is reasoning…" : "Codex is working…"}</div>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>
      </div>

      <ConversationTimeline messages={messages} containerRef={listRef} />
      {showScroll ? <button type="button" onClick={forceBottom} aria-label="Scroll to latest" className="absolute bottom-28 left-1/2 -translate-x-1/2 rounded-full border bg-background p-2 shadow"><ArrowDown className="h-4 w-4" /></button> : null}

      <form onSubmit={submit} className="border-t bg-background/95 px-4 py-4 backdrop-blur">
        <div className="mx-auto max-w-3xl">
          <div className="flex items-end gap-2">
            <textarea
              ref={inputRef}
              value={input}
              rows={1}
              aria-label="Message Codex"
              placeholder="Describe a research or backtesting task…"
              onChange={(event) => setInput(event.target.value)}
              onCompositionStart={() => { composingRef.current = true; }}
              onCompositionEnd={() => { composingRef.current = false; }}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !composingRef.current && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void runPrompt(input);
                }
              }}
              className="max-h-36 min-h-11 flex-1 resize-none rounded-xl border bg-background px-4 py-2.5 text-sm outline-none focus:ring-2 focus:ring-primary/30"
            />
            {messages.length ? <button type="button" onClick={exportChat} title="Export conversation" className="rounded-xl border p-3 text-muted-foreground hover:bg-muted"><Download className="h-4 w-4" /></button> : null}
            {status === "streaming" ? (
              <>
                <button type="submit" disabled={!input.trim()} aria-label="Steer active turn" className="rounded-xl bg-primary p-3 text-primary-foreground disabled:opacity-40"><Send className="h-4 w-4" /></button>
                <button type="button" onClick={() => void cancelTurn()} aria-label="Interrupt turn" className="rounded-xl bg-destructive p-3 text-destructive-foreground"><Square className="h-4 w-4" /></button>
              </>
            ) : (
              <button type="submit" disabled={!input.trim()} aria-label="Send message" className="rounded-xl bg-primary p-3 text-primary-foreground disabled:opacity-40"><Send className="h-4 w-4" /></button>
            )}
          </div>
          <p className="mt-2 px-1 text-[11px] text-muted-foreground">Enter to send · Shift+Enter for a new line · broker tools are read-only</p>
        </div>
      </form>
    </div>
  );
}
