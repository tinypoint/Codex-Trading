from __future__ import annotations

import csv
import json
import math
import re
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from codex_trading.artifacts import ArtifactLayout

_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_MAX_JSON_BYTES = 2 * 1024 * 1024
_MAX_CSV_BYTES = 32 * 1024 * 1024
_MAX_LIST_METRICS_BYTES = 256 * 1024
_MAX_SOURCE_BYTES = 1024 * 1024
_MAX_CSV_ROWS = 100_000
_MAX_CSV_COLUMNS = 256
_MAX_CELL_CHARS = 64 * 1024
_SOURCE_SUFFIXES = {".py", ".json", ".yaml", ".yml", ".toml", ".md", ".txt"}


class RunStoreError(RuntimeError):
    pass


class InvalidRunId(RunStoreError):
    pass


class RunNotFound(RunStoreError):
    pass


class UnsafeRunPath(RunStoreError):
    pass


class ArtifactTooLarge(RunStoreError):
    pass


class MalformedArtifact(RunStoreError):
    pass


def _strict_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number: {value}")


def _finite_number(value: Any) -> float | int | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    if isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit()):
        return int(number)
    return number


class RunArtifactStore:
    """Read canonical backtest run directories through bounded, contained IO."""

    def __init__(self, runs_root: Path) -> None:
        self.runs_root = runs_root.expanduser().resolve()

    def _run_dir(self, run_id: str) -> Path:
        if not _RUN_ID.fullmatch(run_id) or run_id in {".", ".."}:
            raise InvalidRunId("run_id must be a bare run directory name")
        candidate = self.runs_root / run_id
        if not candidate.exists():
            raise RunNotFound(f"Run {run_id} not found")
        resolved = candidate.resolve()
        if resolved.parent != self.runs_root or not resolved.is_dir():
            raise UnsafeRunPath("run directory escapes the configured runs root")
        return resolved

    def _file(self, run_dir: Path, relative: str | Path, *, required: bool = False) -> Path | None:
        try:
            target = ArtifactLayout(run_dir).resolve(relative)
        except ValueError as exc:
            raise UnsafeRunPath(str(exc)) from exc
        if not target.exists():
            if required:
                raise RunNotFound(f"Artifact {Path(relative).as_posix()} not found")
            return None
        resolved = target.resolve()
        if not resolved.is_relative_to(run_dir) or not resolved.is_file():
            raise UnsafeRunPath(f"artifact path is unsafe: {Path(relative).as_posix()}")
        return resolved

    @staticmethod
    def _bounded_text(path: Path, limit: int) -> str:
        size = path.stat().st_size
        if size > limit:
            raise ArtifactTooLarge(f"artifact {path.name} exceeds {limit} bytes")
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise MalformedArtifact(f"artifact {path.name} is not UTF-8") from exc

    def _json(
        self, run_dir: Path, relative: str, *, required: bool = False
    ) -> dict[str, Any] | None:
        path = self._file(run_dir, relative, required=required)
        if path is None:
            return None
        try:
            value = json.loads(
                self._bounded_text(path, _MAX_JSON_BYTES),
                parse_constant=_strict_constant,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            raise MalformedArtifact(f"artifact {relative} contains malformed JSON") from exc
        if not isinstance(value, dict):
            raise MalformedArtifact(f"artifact {relative} must contain a JSON object")
        return value

    def _csv(self, run_dir: Path, relative: str) -> list[dict[str, str]]:
        path = self._file(run_dir, relative)
        if path is None:
            return []
        if path.stat().st_size > _MAX_CSV_BYTES:
            raise ArtifactTooLarge(f"artifact {relative} exceeds {_MAX_CSV_BYTES} bytes")
        rows: list[dict[str, str]] = []
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                fields = reader.fieldnames or []
                if len(fields) > _MAX_CSV_COLUMNS:
                    raise MalformedArtifact(f"artifact {relative} has too many columns")
                for index, row in enumerate(reader):
                    if index >= _MAX_CSV_ROWS:
                        raise ArtifactTooLarge(f"artifact {relative} has too many rows")
                    clean = {str(key or ""): str(value or "") for key, value in row.items()}
                    if any(len(value) > _MAX_CELL_CHARS for value in clean.values()):
                        raise ArtifactTooLarge(f"artifact {relative} contains an oversized cell")
                    rows.append(clean)
        except (csv.Error, UnicodeDecodeError) as exc:
            raise MalformedArtifact(f"artifact {relative} contains malformed CSV") from exc
        return rows

    @staticmethod
    def _warn(warnings: list[str], relative: str, exc: RunStoreError) -> None:
        warnings.append(f"{relative}: {exc}")

    def _optional_json(
        self, run_dir: Path, relative: str, warnings: list[str]
    ) -> dict[str, Any] | None:
        try:
            return self._json(run_dir, relative)
        except UnsafeRunPath:
            raise
        except (ArtifactTooLarge, MalformedArtifact) as exc:
            self._warn(warnings, relative, exc)
            return None

    def _optional_csv(
        self, run_dir: Path, relative: str, warnings: list[str]
    ) -> list[dict[str, str]]:
        try:
            return self._csv(run_dir, relative)
        except UnsafeRunPath:
            raise
        except (ArtifactTooLarge, MalformedArtifact) as exc:
            self._warn(warnings, relative, exc)
            return []

    def list_runs(self, limit: int) -> list[dict[str, Any]]:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")
        if not self.runs_root.is_dir():
            return []
        candidates: list[tuple[int, str]] = []
        for entry in self.runs_root.iterdir():
            if not _RUN_ID.fullmatch(entry.name):
                continue
            try:
                metadata = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not stat.S_ISDIR(metadata.st_mode):
                continue
            candidates.append((metadata.st_mtime_ns, entry.name))
        candidates.sort(reverse=True)

        rows: list[dict[str, Any]] = []
        for _mtime, run_id in candidates:
            try:
                rows.append(self._list_item(run_id))
            except (OSError, RunStoreError):
                continue
            if len(rows) >= limit:
                break
        return rows

    def _list_item(self, run_id: str) -> dict[str, Any]:
        """Read only bounded metadata needed by the report-library row."""
        run_dir = self._run_dir(run_id)
        warnings: list[str] = []
        config = self._optional_json(run_dir, "config.json", warnings) or {}
        request = self._optional_json(run_dir, "req.json", warnings) or {}
        state = self._optional_json(run_dir, "state.json", warnings) or {}
        run_card = self._optional_json(run_dir, "run_card.json", warnings)
        metrics = self._metrics(self._metrics_row(run_dir))
        required_present = all(
            self._file(run_dir, relative) is not None
            for relative in (
                "artifacts/metrics.csv",
                "artifacts/equity.csv",
                "artifacts/trades.csv",
            )
        )
        raw_status = str(state.get("status") or "").lower()
        status = "success" if raw_status == "ok" else raw_status
        if not status:
            status = "success" if metrics and required_present else "unknown"
        context = {
            "codes": self._strings(config.get("codes")),
            "start_date": self._optional_string(config.get("start_date")),
            "end_date": self._optional_string(config.get("end_date")),
        }
        request_context = request.get("context")
        if isinstance(request_context, dict):
            context = {**request_context, **{key: value for key, value in context.items() if value}}
        return {
            "run_id": run_id,
            "status": status,
            "created_at": self._created_at(run_dir, state, run_card),
            "prompt": self._optional_string(request.get("prompt") or config.get("prompt")),
            "total_return": metrics.get("total_return"),
            "sharpe": metrics.get("sharpe"),
            "codes": context.get("codes") or [],
            "start_date": context.get("start_date"),
            "end_date": context.get("end_date"),
        }

    def _metrics_row(self, run_dir: Path) -> list[dict[str, str]]:
        """Read the single metrics record without scanning report-sized CSV files."""
        relative = "artifacts/metrics.csv"
        path = self._file(run_dir, relative)
        if path is None:
            return []
        if path.stat().st_size > _MAX_LIST_METRICS_BYTES:
            raise ArtifactTooLarge(
                f"artifact {relative} exceeds {_MAX_LIST_METRICS_BYTES} bytes for listing"
            )
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                fields = reader.fieldnames or []
                if len(fields) > _MAX_CSV_COLUMNS:
                    raise MalformedArtifact(f"artifact {relative} has too many columns")
                row = next(reader, None)
        except (csv.Error, UnicodeDecodeError) as exc:
            raise MalformedArtifact(f"artifact {relative} contains malformed CSV") from exc
        if row is None:
            return []
        clean = {str(key or ""): str(value or "") for key, value in row.items()}
        if any(len(value) > _MAX_CELL_CHARS for value in clean.values()):
            raise ArtifactTooLarge(f"artifact {relative} contains an oversized cell")
        return [clean]

    def detail(
        self,
        run_id: str,
        *,
        chart_payload: str | None = None,
        chart_symbol: str | None = None,
    ) -> dict[str, Any]:
        if chart_payload not in {None, "summary"}:
            raise ValueError("chart_payload must be 'summary' when provided")
        if chart_symbol and (len(chart_symbol) > 128 or any(c in chart_symbol for c in "/\\\0")):
            raise ValueError("invalid chart_symbol")
        run_dir = self._run_dir(run_id)
        warnings: list[str] = []
        config = self._optional_json(run_dir, "config.json", warnings) or {}
        request = self._optional_json(run_dir, "req.json", warnings) or {}
        state = self._optional_json(run_dir, "state.json", warnings) or {}
        run_card = self._optional_json(run_dir, "run_card.json", warnings)
        validation = self._optional_json(run_dir, "artifacts/validation.json", warnings)
        metrics_rows = self._optional_csv(run_dir, "artifacts/metrics.csv", warnings)
        equity_rows = self._optional_csv(run_dir, "artifacts/equity.csv", warnings)
        trade_rows = self._optional_csv(run_dir, "artifacts/trades.csv", warnings)

        metrics = self._metrics(metrics_rows)
        required_present = all(
            self._file(run_dir, relative) is not None
            for relative in (
                "artifacts/metrics.csv",
                "artifacts/equity.csv",
                "artifacts/trades.csv",
            )
        )
        raw_status = str(state.get("status") or "").lower()
        status = "success" if raw_status == "ok" else raw_status
        if not status:
            status = "success" if metrics and required_present else "unknown"
            warnings.append(
                "state.json missing; status inferred from the persisted artifact contract"
            )

        context = {
            "codes": self._strings(config.get("codes")),
            "start_date": self._optional_string(config.get("start_date")),
            "end_date": self._optional_string(config.get("end_date")),
            "interval": self._optional_string(config.get("interval")),
            "source": self._optional_string(config.get("source")),
        }
        request_context = request.get("context")
        if isinstance(request_context, dict):
            context = {**request_context, **{k: v for k, v in context.items() if v}}
        prompt = self._optional_string(request.get("prompt") or config.get("prompt"))
        chart_symbols = self._chart_symbols(run_dir, context, warnings)
        if chart_symbol and chart_symbol not in chart_symbols:
            raise ValueError("chart_symbol is not available for this run")

        include_charts = chart_payload != "summary" or bool(chart_symbol)
        price_series: dict[str, list[dict[str, Any]]] = {}
        indicators: dict[str, dict[str, list[dict[str, Any]]]] = {}
        markers: list[dict[str, Any]] = []
        if include_charts:
            selected = {chart_symbol} if chart_symbol else set(chart_symbols)
            price_series = self._price_series(run_dir, selected, warnings)
            periods = config.get("analysis_periods")
            normalized_periods = (
                [int(value) for value in periods if isinstance(value, int) and 1 < value <= 500]
                if isinstance(periods, list)
                else [5, 20]
            )
            indicators = self._indicators(price_series, normalized_periods)
            markers = self._trade_markers(trade_rows, selected)

        created_at = self._created_at(run_dir, state, run_card)
        artifacts = self._artifacts(run_dir)
        return {
            "status": status,
            "run_id": run_id,
            "created_at": created_at,
            "prompt": prompt,
            "elapsed_seconds": _finite_number(state.get("elapsed_seconds")),
            "reason": self._optional_string(state.get("reason")),
            "run_directory": f"runs/{run_id}",
            "run_stage": self._optional_string(state.get("stage"))
            or ("backtest_complete" if status == "success" else status),
            "run_context": context,
            "metrics": metrics or None,
            "artifacts": artifacts,
            "run_card": run_card,
            "validation": validation,
            "chart_symbols": chart_symbols,
            "price_series": price_series,
            "indicator_series": indicators,
            "trade_markers": markers,
            "equity_curve": self._equity_curve(equity_rows),
            "trade_log": trade_rows,
            "run_logs": [],
            "artifacts_equity_csv": equity_rows,
            "artifacts_metrics_csv": metrics_rows,
            "artifacts_trades_csv": trade_rows,
            "warnings": warnings,
        }

    def code(self, run_id: str) -> dict[str, str]:
        run_dir = self._run_dir(run_id)
        raw_dir = ArtifactLayout(run_dir).code_dir
        if not raw_dir.exists():
            raise RunNotFound(f"Code directory for run {run_id} not found")
        resolved = raw_dir.resolve()
        if not resolved.is_relative_to(run_dir) or not resolved.is_dir():
            raise UnsafeRunPath("code directory is unsafe")
        output: dict[str, str] = {}
        total = 0
        for path in sorted(resolved.iterdir()):
            if not path.is_file() or path.suffix.lower() not in _SOURCE_SUFFIXES:
                continue
            safe = path.resolve()
            if not safe.is_relative_to(run_dir):
                raise UnsafeRunPath(f"source path is unsafe: {path.name}")
            text = self._bounded_text(safe, _MAX_SOURCE_BYTES)
            total += len(text.encode())
            if total > 4 * _MAX_SOURCE_BYTES:
                raise ArtifactTooLarge("run source bundle exceeds 4194304 bytes")
            output[path.name] = text
        return output

    def pine(self, run_id: str) -> dict[str, Any]:
        run_dir = self._run_dir(run_id)
        path = self._file(run_dir, "artifacts/strategy.pine")
        if path is None:
            return {"exists": False, "content": None}
        return {"exists": True, "content": self._bounded_text(path, _MAX_SOURCE_BYTES)}

    def _artifacts(self, run_dir: Path) -> list[dict[str, Any]]:
        artifacts_dir = ArtifactLayout(run_dir).artifacts_dir
        if not artifacts_dir.exists():
            return []
        resolved_dir = artifacts_dir.resolve()
        if not resolved_dir.is_relative_to(run_dir) or not resolved_dir.is_dir():
            raise UnsafeRunPath("artifacts directory is unsafe")
        output: list[dict[str, Any]] = []
        for path in sorted(resolved_dir.iterdir()):
            if not path.is_file():
                continue
            safe = path.resolve()
            if not safe.is_relative_to(run_dir):
                raise UnsafeRunPath(f"artifact path is unsafe: {path.name}")
            output.append(
                {
                    "name": path.name,
                    "path": f"artifacts/{path.name}",
                    "type": path.suffix.lstrip(".") or "unknown",
                    "size": safe.stat().st_size,
                    "exists": True,
                }
            )
        return output

    def _chart_symbols(
        self, run_dir: Path, context: dict[str, Any], warnings: list[str]
    ) -> list[str]:
        symbols = set(self._strings(context.get("codes")))
        artifacts = ArtifactLayout(run_dir).artifacts_dir
        if artifacts.is_dir():
            for path in artifacts.glob("ohlcv_*.csv"):
                safe = path.resolve()
                if not safe.is_relative_to(run_dir):
                    raise UnsafeRunPath(f"price artifact path is unsafe: {path.name}")
                symbol = path.stem.removeprefix("ohlcv_")
                if symbol:
                    symbols.add(symbol)
        price_rows = self._optional_csv(run_dir, "artifacts/price_series.csv", warnings)
        symbols.update(str(row.get("code") or "") for row in price_rows if row.get("code"))
        return sorted(symbols)

    def _price_series(
        self, run_dir: Path, selected: set[str], warnings: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        generic = self._optional_csv(run_dir, "artifacts/price_series.csv", warnings)
        rows: list[tuple[str, dict[str, str]]] = []
        if generic:
            rows.extend((str(row.get("code") or ""), row) for row in generic)
        else:
            artifacts = ArtifactLayout(run_dir).artifacts_dir
            for path in sorted(artifacts.glob("ohlcv_*.csv")) if artifacts.is_dir() else []:
                symbol = path.stem.removeprefix("ohlcv_")
                if selected and symbol not in selected:
                    continue
                relative = f"artifacts/{path.name}"
                rows.extend(
                    (symbol, row) for row in self._optional_csv(run_dir, relative, warnings)
                )
        output: dict[str, list[dict[str, Any]]] = {}
        for symbol, row in rows:
            if not symbol or (selected and symbol not in selected):
                continue
            timestamp = (
                row.get("timestamp")
                or row.get("time")
                or row.get("trade_date")
                or row.get("date")
                or row.get("")
                or ""
            )
            values = {
                key: _finite_number(row.get(key))
                for key in ("open", "high", "low", "close", "volume")
            }
            if not timestamp or any(values[key] is None for key in values):
                continue
            output.setdefault(symbol, []).append(
                {"time": timestamp[:10], "timestamp": timestamp, "code": symbol, **values}
            )
        for bars in output.values():
            bars.sort(key=lambda bar: str(bar["timestamp"]))
        return output

    @staticmethod
    def _indicators(
        price_series: dict[str, list[dict[str, Any]]], periods: list[int]
    ) -> dict[str, dict[str, list[dict[str, Any]]]]:
        output: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for symbol, bars in price_series.items():
            closes = [float(bar["close"]) for bar in bars]
            series: dict[str, list[dict[str, Any]]] = {}
            for period in sorted(set(periods)):
                series[f"ma{period}"] = [
                    {
                        "time": bar["time"],
                        "value": (
                            round(sum(closes[index - period + 1 : index + 1]) / period, 6)
                            if index + 1 >= period
                            else None
                        ),
                    }
                    for index, bar in enumerate(bars)
                ]
            output[symbol] = series
        return output

    @staticmethod
    def _trade_markers(rows: list[dict[str, str]], selected: set[str]) -> list[dict[str, Any]]:
        markers: list[dict[str, Any]] = []
        for row in rows:
            symbol = str(row.get("code") or "")
            if selected and symbol not in selected:
                continue
            side = str(row.get("side") or "").upper()
            timestamp = str(row.get("timestamp") or "")
            price = _finite_number(row.get("price"))
            if side not in {"BUY", "SELL"} or not timestamp or price is None:
                continue
            markers.append(
                {
                    "time": timestamp[:10],
                    "timestamp": timestamp,
                    "code": symbol,
                    "side": side,
                    "price": price,
                    "qty": _finite_number(row.get("qty")),
                    "reason": row.get("reason") or None,
                    "text": f"{side} {symbol}".strip(),
                }
            )
        return markers

    @staticmethod
    def _metrics(rows: list[dict[str, str]]) -> dict[str, float | int]:
        if not rows:
            return {}
        output: dict[str, float | int] = {}
        for key, value in rows[0].items():
            number = _finite_number(value)
            if key and number is not None:
                output[key] = (
                    int(number) if key in {"trade_count", "max_consecutive_loss"} else number
                )
        return output

    @staticmethod
    def _equity_curve(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
        output: list[dict[str, Any]] = []
        for row in rows:
            timestamp = row.get("timestamp") or row.get("time") or ""
            equity = _finite_number(row.get("equity"))
            if not timestamp or equity is None:
                continue
            output.append(
                {
                    "time": timestamp,
                    "equity": equity,
                    "drawdown": _finite_number(row.get("drawdown")),
                }
            )
        return output

    @staticmethod
    def _strings(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item) for item in value if isinstance(item, str) and item]

    @staticmethod
    def _optional_string(value: Any) -> str | None:
        return value if isinstance(value, str) and value else None

    @staticmethod
    def _created_at(run_dir: Path, state: dict[str, Any], run_card: dict[str, Any] | None) -> str:
        for value in (
            state.get("created_at"),
            (run_card or {}).get("generated_at"),
        ):
            if isinstance(value, str) and value:
                return value
        return datetime.fromtimestamp(run_dir.stat().st_mtime, tz=UTC).isoformat()
