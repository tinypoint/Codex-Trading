from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date
from typing import Any

import pandas as pd

from codex_trading.factors.bench import run_bench
from codex_trading.factors.registry import Registry, get_default_registry
from codex_trading.market_data.service import fetch_market_data

_PERIOD_YEAR = re.compile(r"(\d{4})-(\d{4})\Z")
_PERIOD_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})\Z")
_UNIVERSE_SYMBOLS = {
    "csi300": ["000001.SZ", "600519.SH", "000858.SZ", "601318.SH", "600036.SH"],
    "sp500": ["AAPL.US", "MSFT.US", "NVDA.US", "AMZN.US", "META.US"],
    "btc-usdt": ["BTC-USDT", "ETH-USDT", "SOL-USDT", "XRP-USDT", "DOGE-USDT"],
}
_TIME_KEYS = ("timestamp", "datetime", "date", "trade_date", "time", "index")
_PANEL_KEYS = ("open", "high", "low", "close", "volume", "amount", "vwap")


class AlphaJobError(RuntimeError):
    pass


class AlphaJobCancelled(AlphaJobError):
    pass


def parse_period(period: str) -> tuple[str, str]:
    match = _PERIOD_DATE.fullmatch(period)
    if match:
        start, end = match.groups()
    else:
        match = _PERIOD_YEAR.fullmatch(period)
        if not match:
            raise ValueError("period must be YYYY-YYYY or YYYY-MM-DD/YYYY-MM-DD")
        start, end = f"{match.group(1)}-01-01", f"{match.group(2)}-12-31"
    start_date, end_date = date.fromisoformat(start), date.fromisoformat(end)
    if start_date >= end_date:
        raise ValueError("period start must be before end")
    if (end_date - start_date).days > 3660:
        raise ValueError("period cannot exceed 10 years")
    return start, end


def load_universe_panel(
    universe: str, period: str
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    symbols = _UNIVERSE_SYMBOLS.get(universe)
    if symbols is None:
        raise ValueError(f"unknown universe {universe!r}")
    start, end = parse_period(period)
    payload = fetch_market_data(
        codes=symbols,
        start_date=start,
        end_date=end,
        source="auto",
        interval="1D",
        max_rows=0,
    )
    unresolved = set(str(item) for item in payload.get("_unresolved") or [])
    long_rows: list[dict[str, Any]] = []
    for symbol in symbols:
        rows = payload.get(symbol)
        if not isinstance(rows, list):
            unresolved.add(symbol)
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            timestamp = next((row.get(key) for key in _TIME_KEYS if row.get(key) is not None), None)
            try:
                parsed = pd.Timestamp(timestamp)
            except (TypeError, ValueError):
                continue
            record: dict[str, Any] = {"timestamp": parsed, "symbol": symbol}
            for key in _PANEL_KEYS:
                try:
                    value = float(row.get(key))
                except (TypeError, ValueError):
                    value = math.nan
                record[key] = value if math.isfinite(value) else math.nan
            long_rows.append(record)
    resolved = [symbol for symbol in symbols if symbol not in unresolved]
    if len(resolved) < 2 or not long_rows:
        missing = ", ".join(sorted(unresolved)) or "all configured symbols"
        raise AlphaJobError(f"universe provider returned insufficient data; unavailable: {missing}")
    frame = pd.DataFrame(long_rows)
    panel: dict[str, pd.DataFrame] = {}
    for key in _PANEL_KEYS:
        wide = frame.pivot_table(index="timestamp", columns="symbol", values=key, aggfunc="last")
        if not wide.empty and not wide.isna().all().all():
            panel[key] = wide.sort_index()
    if "close" not in panel or panel["close"].shape[1] < 2 or len(panel["close"]) < 20:
        raise AlphaJobError("universe needs at least 2 symbols and 20 close-price observations")
    fingerprint = hashlib.sha256(
        pd.util.hash_pandas_object(panel["close"], index=True).values.tobytes()
    ).hexdigest()
    return panel, {
        "universe": universe,
        "scope": "representative_basket",
        "symbols": list(panel["close"].columns),
        "period": period,
        "input_fingerprint": fingerprint,
    }


def _finite(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(key): _finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite(item) for item in value]
    return value


class AlphaJobManager:
    """Bounded process-local background jobs for deterministic factor analysis.

    Cancellation is cooperative: the UI becomes terminal immediately and the
    cancel event stops factor progress callbacks, but Python cannot hard-kill a
    panel loader already running in a thread. Such a worker keeps its concurrency
    slot until it really returns.
    """

    def __init__(
        self,
        *,
        registry: Registry | None = None,
        panel_loader: Callable[[str, str], tuple[dict[str, pd.DataFrame], dict[str, Any]]] = (
            load_universe_panel
        ),
        max_active: int = 2,
        timeout_seconds: float = 300,
        terminal_ttl_seconds: float = 3600,
        terminal_capacity: int = 200,
        shutdown_drain_seconds: float = 1,
    ) -> None:
        self.registry = registry or get_default_registry()
        self.panel_loader = panel_loader
        self.max_active = max_active
        self.timeout_seconds = timeout_seconds
        self.terminal_ttl_seconds = terminal_ttl_seconds
        self.terminal_capacity = terminal_capacity
        self.shutdown_drain_seconds = shutdown_drain_seconds
        self.jobs: dict[str, dict[str, Any]] = {}
        self.tasks: set[asyncio.Task[Any]] = set()
        self._workers: dict[str, Future[None]] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max_active, thread_name_prefix="alpha-job")
        self._shutting_down = False

    def _reserve(self, kind: str, request: dict[str, Any]) -> str:
        with self._lock:
            self._prune_locked()
            if self._shutting_down:
                raise AlphaJobError("alpha job manager is shutting down")
            active = sum(bool(job.get("worker_inflight")) for job in self.jobs.values())
            if active >= self.max_active:
                raise AlphaJobError("too many active alpha jobs")
            job_id = uuid.uuid4().hex
            self.jobs[job_id] = {
                "job_id": job_id,
                "kind": kind,
                "status": "queued",
                "request": request,
                "progress": {"n_done": 0, "n_total": 0, "current_alpha_id": None},
                "result": None,
                "error": None,
                "cancel": threading.Event(),
                "created_at": time.time(),
                "worker_inflight": True,
            }
            return job_id

    def start(self, kind: str, request: dict[str, Any]) -> str:
        job_id = self._reserve(kind, request)
        try:
            worker = self._executor.submit(self._run_blocking, job_id)
        except RuntimeError as exc:
            self._finish_error(job_id, "alpha worker is unavailable")
            with self._lock:
                self.jobs[job_id]["worker_inflight"] = False
            raise AlphaJobError("alpha worker is unavailable") from exc
        with self._lock:
            self._workers[job_id] = worker
        worker.add_done_callback(lambda future: self._worker_done(job_id, future))
        task = asyncio.create_task(self._watch_timeout(job_id, worker))
        self.tasks.add(task)
        task.add_done_callback(self._task_done)
        return job_id

    async def _watch_timeout(self, job_id: str, worker: Future[None]) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while not worker.done() and time.monotonic() < deadline:
            await asyncio.sleep(min(0.05, max(0, deadline - time.monotonic())))
        if not worker.done():
            self._mark_terminal(
                job_id,
                status="error",
                message="alpha job exceeded its time limit; worker is draining cooperatively",
                signal_cancel=True,
            )

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self.tasks.discard(task)
        if task.cancelled():
            return
        try:
            task.result()
        except Exception:
            # Timeout watchers contain no user code. Consume any unexpected
            # exception so the loop never reports an unhandled task error.
            return

    def _worker_done(self, job_id: str, worker: Future[None]) -> None:
        try:
            worker.result()
        except Exception:
            self._finish_error(job_id, "internal alpha job error")
        with self._lock:
            self._workers.pop(job_id, None)
            job = self.jobs.get(job_id)
            if job is not None:
                job["worker_inflight"] = False
                job["worker_finished_at"] = time.time()
            self._prune_locked()

    def _run_blocking(self, job_id: str) -> None:
        with self._lock:
            job = self.jobs[job_id]
            if job["status"] in {"done", "error", "cancelled"}:
                return
            job["status"] = "running"
            request = dict(job["request"])
        try:
            panel, dataset = self.panel_loader(request["universe"], request["period"])
            if job["kind"] == "bench":
                result = self._bench(job_id, panel, request)
            else:
                result = self._compare(job_id, panel, request)
            result["dataset"] = dataset
        except AlphaJobCancelled:
            self.cancel(job_id, "alpha job cancelled")
            return
        except (AlphaJobError, KeyError, RuntimeError, ValueError) as exc:
            self._finish_error(job_id, str(exc))
            return
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None or job["cancel"].is_set():
                return
            job["status"] = "done"
            job["result"] = _finite(result)
            job["finished_at"] = time.time()

    def _progress(self, job_id: str) -> Callable[[int, int, str], None]:
        def update(done: int, total: int, alpha_id: str) -> None:
            with self._lock:
                job = self.jobs.get(job_id)
                if job is None or job["cancel"].is_set():
                    raise AlphaJobCancelled
                job["progress"] = {
                    "n_done": int(done),
                    "n_total": int(total),
                    "current_alpha_id": alpha_id,
                }

        return update

    def _bench(
        self, job_id: str, panel: dict[str, pd.DataFrame], request: dict[str, Any]
    ) -> dict[str, Any]:
        result = run_bench(
            request["zoo"],
            panel,
            top=request["top"],
            registry=self.registry,
            on_progress=self._progress(job_id),
        )
        if result.get("status") != "ok":
            raise AlphaJobError(str(result.get("error") or "benchmark failed"))
        rows = result.pop("rows", [])
        skipped = result.pop("skipped", [])
        reversed_rows = sorted(rows, key=lambda row: float(row.get("ic_mean") or 0))
        result["skipped"] = len(skipped)
        result["dead_examples"] = [
            {
                "id": row["id"],
                "ic_mean": row["ic_mean"],
                "ir": row["ir"],
                "theme": row.get("theme", []),
                "formula_latex": row.get("formula_latex", ""),
                "category": row.get("_category", "dead"),
            }
            for row in reversed_rows[: min(5, request["top"])]
        ]
        return result

    def _compare(
        self, job_id: str, panel: dict[str, pd.DataFrame], request: dict[str, Any]
    ) -> dict[str, Any]:
        ids = request["alpha_ids"]
        sort = request["sort"]
        grouped: dict[str, list[str]] = {}
        skipped: list[dict[str, str]] = []
        for alpha_id in ids:
            try:
                grouped.setdefault(self.registry.get(alpha_id).zoo, []).append(alpha_id)
            except KeyError:
                skipped.append({"id": alpha_id, "reason": "unknown alpha id"})
        rows: list[dict[str, Any]] = []
        base = 0
        progress = self._progress(job_id)
        for zoo, selected in sorted(grouped.items()):
            result = run_bench(
                zoo,
                panel,
                top=len(selected),
                only=selected,
                registry=self.registry,
                on_progress=lambda done, _total, alpha_id, offset=base: progress(
                    offset + done, len(ids), alpha_id
                ),
            )
            for row in result.get("rows", []):
                rows.append({**row, "zoo": zoo})
            skipped.extend(
                {"id": str(item.get("id")), "reason": str(item.get("reason", ""))}
                for item in result.get("skipped", [])
            )
            base += len(selected)
        if not rows:
            raise AlphaJobError("no requested alphas could be evaluated")
        ranked = sorted(rows, key=lambda row: float(row.get(sort) or 0), reverse=True)
        best = float(ranked[0].get(sort) or 0)
        delta_key = f"delta_{sort}_vs_best"
        ranking = [
            {
                "rank": index,
                "id": row["id"],
                "zoo": row["zoo"],
                "ic_mean": row["ic_mean"],
                "ic_std": row["ic_std"],
                "ir": row["ir"],
                "ic_positive_ratio": row["ic_positive_ratio"],
                "ic_count": row["ic_count"],
                delta_key: round(float(row.get(sort) or 0) - best, 6),
            }
            for index, row in enumerate(ranked, start=1)
        ]
        return {
            "status": "ok",
            "universe": request["universe"],
            "period": request["period"],
            "sort": sort,
            "n_compared": len(ranking),
            "n_skipped": len(skipped),
            "winner": ranking[0]["id"],
            "ranking": ranking,
            "skipped": skipped,
        }

    def snapshot(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._prune_locked()
            job = self.jobs.get(job_id)
            if job is None:
                return None
            return {key: value for key, value in job.items() if key not in {"cancel"}}

    def cancel(self, job_id: str, reason: str = "alpha job cancelled") -> bool:
        return self._mark_terminal(job_id, status="cancelled", message=reason, signal_cancel=True)

    def _mark_terminal(
        self, job_id: str, *, status: str, message: str, signal_cancel: bool
    ) -> bool:
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None or job["status"] in {"done", "error", "cancelled"}:
                return False
            if signal_cancel:
                job["cancel"].set()
            job["status"] = status
            job["error"] = message[:500]
            job["finished_at"] = time.time()
            self._prune_locked()
            return True

    def _finish_error(self, job_id: str, message: str) -> None:
        with self._lock:
            job = self.jobs.get(job_id)
            if job is not None and job["status"] not in {"done", "cancelled"}:
                job["status"] = "error"
                job["error"] = message[:500]
                job["finished_at"] = time.time()
                self._prune_locked()

    def _prune_locked(self) -> None:
        cutoff = time.time() - self.terminal_ttl_seconds
        stale = [
            job_id
            for job_id, job in self.jobs.items()
            if job["status"] in {"done", "error", "cancelled"}
            and not job.get("worker_inflight")
            and job.get("finished_at", 0) < cutoff
        ]
        for job_id in stale:
            self.jobs.pop(job_id, None)
        terminal = sorted(
            (
                (job_id, job)
                for job_id, job in self.jobs.items()
                if job["status"] in {"done", "error", "cancelled"}
                and not job.get("worker_inflight")
            ),
            key=lambda item: (item[1].get("finished_at", 0), item[1]["created_at"]),
        )
        for job_id, _job in terminal[: max(0, len(terminal) - self.terminal_capacity)]:
            self.jobs.pop(job_id, None)

    async def shutdown(self) -> None:
        with self._lock:
            self._shutting_down = True
        for job_id in list(self.jobs):
            self.cancel(job_id, "server shutting down")
        if self.tasks:
            for task in tuple(self.tasks):
                task.cancel()
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
        deadline = time.monotonic() + self.shutdown_drain_seconds
        while time.monotonic() < deadline:
            with self._lock:
                if not self._workers:
                    break
            await asyncio.sleep(0.01)
        with self._lock:
            for job_id in self._workers:
                job = self.jobs.get(job_id)
                if job is not None:
                    job["shutdown_drain_timed_out"] = True
        self._executor.shutdown(wait=False, cancel_futures=True)


def sse_frame(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(_finite(payload), ensure_ascii=False)}\n\n"
