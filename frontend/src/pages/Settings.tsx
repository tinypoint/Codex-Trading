import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, RefreshCw, Server, XCircle } from "lucide-react";
import { api, type SystemStatus } from "@/lib/api";

export function Settings() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setStatus(await api.getSystemStatus());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to read system status.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <main className="min-h-screen p-6 lg:p-8">
      <div className="mx-auto flex max-w-5xl flex-col gap-6">
        <header className="flex items-end justify-between border-b pb-6">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-xs text-muted-foreground">
              <Server className="h-3.5 w-3.5" /> Read-only diagnostics
            </div>
            <h1 className="text-3xl font-bold tracking-tight">System status</h1>
            <p className="mt-2 text-sm text-muted-foreground">Codex app-server, MCP, and data-source availability. Secrets are never shown.</p>
          </div>
          <button onClick={refresh} className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} Refresh
          </button>
        </header>

        {error ? <div role="alert" className="flex gap-2 rounded-md border border-amber-500/40 p-4 text-sm"><AlertTriangle className="h-4 w-4" />{error}</div> : null}

        {status ? (
          <>
            <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <StatusCard label="Codex installed" ready={status.codex_installed} detail={status.codex_version || "Version unavailable"} />
              <StatusCard label="App server" ready={status.app_server_running && status.app_server_initialized} detail={status.app_server_initialized ? "Initialized" : "Unavailable"} />
              <StatusCard label="Codex account" ready={status.logged_in === true} detail={status.logged_in === null ? "Unknown" : status.logged_in ? "Signed in" : "Sign-in required"} />
              <StatusCard label="Project config" ready={status.config_present} detail={status.config_present ? "Present" : "Missing"} />
            </section>

            <section className="grid gap-4 lg:grid-cols-2">
              <Panel title={`MCP servers · ${status.expected_mcp_tools} expected tools`}>
                {status.mcp_servers.length ? status.mcp_servers.map((server) => (
                  <Row key={server.name} label={server.name} value={`${server.status} · ${server.tools} tools`} ready={server.status === "ready" || server.status === "connected"} />
                )) : <p className="text-sm text-muted-foreground">No MCP server status reported.</p>}
              </Panel>
              <Panel title="Data-source environment">
                {Object.entries(status.environment).map(([name, ready]) => <Row key={name} label={name.replace(/_/g, " ")} value={ready ? "available" : "not configured"} ready={ready} />)}
              </Panel>
            </section>

            <Panel title="Paths and diagnostics">
              <PathRow label="Repository" value={status.repository_root} />
              <PathRow label="Codex home" value={status.codex_home} />
              <PathRow label="Config" value={status.config_file} />
              {status.last_error ? <div className="mt-3 rounded-md border border-amber-500/30 p-3 text-sm">{status.last_error}</div> : null}
            </Panel>
          </>
        ) : null}
      </div>
    </main>
  );
}

function StatusCard({ label, ready, detail }: { label: string; ready: boolean; detail: string }) {
  return <article className="rounded-md border p-4"><div className="flex items-center justify-between text-sm font-medium"><span>{label}</span>{ready ? <CheckCircle2 className="h-4 w-4 text-success" /> : <XCircle className="h-4 w-4 text-muted-foreground" />}</div><p className="mt-3 text-xs text-muted-foreground">{detail}</p></article>;
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="rounded-md border p-5"><h2 className="mb-4 font-semibold">{title}</h2><div className="grid gap-3">{children}</div></section>;
}

function Row({ label, value, ready }: { label: string; value: string; ready: boolean }) {
  return <div className="flex items-center justify-between border-b pb-2 text-sm last:border-0"><span className="capitalize">{label}</span><span className={ready ? "text-success" : "text-muted-foreground"}>{value}</span></div>;
}

function PathRow({ label, value }: { label: string; value: string }) {
  return <div className="grid gap-1 text-sm sm:grid-cols-[7rem_1fr]"><span className="text-muted-foreground">{label}</span><code className="break-all text-xs">{value}</code></div>;
}
