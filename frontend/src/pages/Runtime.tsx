import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Loader2, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { api, type TradingProfile, type TradingResult } from "@/lib/api";

type ReadAction = "check" | "account" | "positions" | "orders" | "quote" | "history";

export function Runtime() {
  const [profiles, setProfiles] = useState<TradingProfile[]>([]);
  const [profileId, setProfileId] = useState("");
  const [symbol, setSymbol] = useState("AAPL.US");
  const [result, setResult] = useState<TradingResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState<ReadAction | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadProfiles = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await api.getTradingProfiles();
      setProfiles(response.profiles);
      setProfileId((current) => current || response.selected_profile || response.profiles[0]?.id || "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load connector profiles.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProfiles();
  }, [loadProfiles]);

  async function selectProfile(next: string) {
    setProfileId(next);
    setResult(null);
    if (!next) return;
    try {
      await api.selectTradingProfile(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save the local selection.");
    }
  }

  async function inspect(action: ReadAction) {
    if (!profileId) return;
    setRunning(action);
    setError(null);
    try {
      const response = await runReadAction(action, profileId, symbol.trim());
      setResult(response);
    } catch (reason) {
      setResult(null);
      setError(reason instanceof Error ? reason.message : "Connector request failed.");
    } finally {
      setRunning(null);
    }
  }

  const requiresSymbol = (action: ReadAction) => action === "quote" || action === "history";

  return (
    <main className="min-h-screen p-6 lg:p-8">
      <div className="mx-auto flex max-w-5xl flex-col gap-6">
        <header className="flex flex-col gap-4 border-b pb-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-xs text-muted-foreground">
              <ShieldCheck className="h-3.5 w-3.5" /> Read-only trading
            </div>
            <h1 className="text-3xl font-bold tracking-tight">Trading data workbench</h1>
            <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
              Inspect accounts, positions, orders, executions, quotes, and history. This surface cannot place,
              modify, or cancel orders.
            </p>
          </div>
          <button className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm" onClick={loadProfiles}>
            <RefreshCw className="h-4 w-4" /> Refresh profiles
          </button>
        </header>

        {error ? (
          <div role="alert" className="flex gap-2 rounded-md border border-amber-500/40 bg-amber-500/5 p-4 text-sm">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" /> {error}
          </div>
        ) : null}

        <section className="grid gap-4 rounded-md border p-5 md:grid-cols-2">
          <label className="grid gap-2 text-sm font-medium">
            Connector profile
            <select
              aria-label="Connector profile"
              className="rounded-md border bg-background px-3 py-2"
              value={profileId}
              disabled={loading}
              onChange={(event) => void selectProfile(event.target.value)}
            >
              {profiles.length === 0 ? <option value="">No profiles configured</option> : null}
              {profiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.label} · {profile.environment} · read-only
                </option>
              ))}
            </select>
          </label>
          <label className="grid gap-2 text-sm font-medium">
            Symbol for quote/history
            <input
              aria-label="Symbol for quote/history"
              className="rounded-md border bg-background px-3 py-2 font-mono"
              maxLength={64}
              value={symbol}
              onChange={(event) => setSymbol(event.target.value)}
            />
          </label>
        </section>

        <section aria-label="Read-only actions" className="flex flex-wrap gap-2">
          {(["check", "account", "positions", "orders", "quote", "history"] as ReadAction[]).map((action) => (
            <button
              key={action}
              type="button"
              disabled={!profileId || running !== null || (requiresSymbol(action) && !symbol.trim())}
              onClick={() => void inspect(action)}
              className="inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm capitalize transition hover:bg-muted disabled:opacity-50"
            >
              {running === action ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
              {action === "orders" ? "Orders + executions" : action}
            </button>
          ))}
        </section>

        <section className="min-h-64 rounded-md border">
          <div className="border-b px-4 py-3 text-sm font-medium">Connector response</div>
          {result ? (
            <pre className="max-h-[32rem] overflow-auto p-4 text-xs">{JSON.stringify(result, null, 2)}</pre>
          ) : (
            <p className="p-6 text-sm text-muted-foreground">Choose a read action to inspect a redacted response.</p>
          )}
        </section>
      </div>
    </main>
  );
}

function runReadAction(action: ReadAction, profileId: string, symbol: string): Promise<TradingResult> {
  switch (action) {
    case "check":
      return api.checkTradingProfile(profileId);
    case "account":
      return api.getTradingAccount(profileId);
    case "positions":
      return api.getTradingPositions(profileId);
    case "orders":
      return api.getTradingOrders(profileId, true);
    case "quote":
      return api.getTradingQuote(profileId, symbol);
    case "history":
      return api.getTradingHistory(profileId, symbol);
  }
}
