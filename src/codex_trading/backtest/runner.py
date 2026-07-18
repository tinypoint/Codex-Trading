from __future__ import annotations

import ast
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from codex_trading.backtest.engines.china_a import ChinaAEngine
from codex_trading.backtest.engines.composite import CompositeEngine
from codex_trading.backtest.engines.crypto import CryptoEngine
from codex_trading.backtest.engines.global_equity import GlobalEquityEngine
from codex_trading.backtest.engines.options_portfolio import run_options_backtest
from codex_trading.contracts.config import load_backtest_config
from codex_trading.market_data.loaders.local import LocalLoader

_FORBIDDEN_IMPORTS = {
    "asyncio",
    "httpx",
    "os",
    "pathlib",
    "requests",
    "shutil",
    "socket",
    "subprocess",
}
_FORBIDDEN_CALLS = {"compile", "eval", "exec", "open", "__import__"}
_ALLOWED_IMPORTS = {
    "collections",
    "dataclasses",
    "decimal",
    "math",
    "numpy",
    "pandas",
    "re",
    "statistics",
    "typing",
}
_RESULT_PREFIX = "CODEX_TRADING_RESULT="


def validate_signal_source(path: Path) -> None:
    """Reject generated strategy code with direct I/O or process/network access."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots = {alias.name.split(".", 1)[0] for alias in node.names}
            forbidden = roots & _FORBIDDEN_IMPORTS
            if forbidden:
                raise ValueError(f"signal engine imports forbidden module: {sorted(forbidden)[0]}")
            unsupported = roots - _ALLOWED_IMPORTS
            if unsupported:
                raise ValueError(
                    f"signal engine imports unsupported module: {sorted(unsupported)[0]}"
                )
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".", 1)[0]
            if root in _FORBIDDEN_IMPORTS:
                raise ValueError(f"signal engine imports forbidden module: {root}")
            if root not in _ALLOWED_IMPORTS:
                raise ValueError(f"signal engine imports unsupported module: {root}")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FORBIDDEN_CALLS
        ):
            raise ValueError(f"signal engine calls forbidden builtin: {node.func.id}")


def _load_signal_module(path: Path) -> ModuleType:
    validate_signal_source(path)
    spec = importlib.util.spec_from_file_location(
        "codex_trading_generated_signal_engine",
        path,
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load SignalEngine module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _execute_backtest_directory(run_dir: Path) -> dict[str, Any]:
    """Worker entry: execute one validated local backtest directory."""
    root = run_dir.resolve()
    config_path = root / "config.json"
    signal_path = root / "code" / "signal_engine.py"
    if not config_path.is_file():
        raise FileNotFoundError(config_path)
    if not signal_path.is_file():
        raise FileNotFoundError(signal_path)
    config = load_backtest_config(config_path).model_dump(
        mode="python",
        exclude_none=True,
    )
    source = str(config.get("source", "auto"))
    bridge_path: Path | None = None
    previous: Path | None = None
    if source == "local":
        bridge = config.get("data_bridge")
        if not isinstance(bridge, dict):
            raise ValueError("local runner requires config.data_bridge")
        bridge_path = root / ".data-bridge.yaml"
        import yaml

        bridge_path.write_text(yaml.safe_dump(bridge), encoding="utf-8")
        from codex_trading.market_data.loaders import local

        previous = local._CONFIG_PATH
        local._CONFIG_PATH = bridge_path
        loader = LocalLoader()
    elif source == "auto":
        from codex_trading.market_data.loaders.auto import AutoLoader

        loader = AutoLoader()
    else:
        from codex_trading.market_data.loaders.registry import get_loader_cls_with_fallback

        loader = get_loader_cls_with_fallback(source)()
    try:
        signal_module = _load_signal_module(signal_path)
        signal_class = getattr(signal_module, "SignalEngine", None)
        if signal_class is None:
            raise TypeError("signal_engine.py must define SignalEngine")
        codes = config.get("codes", [])
        if config.get("engine") == "options":
            return run_options_backtest(config, loader, signal_class(), root)
        markets = {
            "china_a"
            if code.endswith((".SZ", ".SH", ".BJ"))
            else "crypto"
            if code.endswith("-USDT")
            else "hk"
            if code.endswith(".HK")
            else "equity"
            if code.endswith((".US", ".NS", ".BO"))
            else "futures"
            for code in codes
        }
        if len(markets) > 1 or "futures" in markets:
            engine = CompositeEngine(config, codes)
        elif codes and all(code.endswith((".SZ", ".SH", ".BJ")) for code in codes):
            engine = ChinaAEngine(config)
        elif codes and all(code.endswith("-USDT") for code in codes):
            engine = CryptoEngine(config)
        else:
            market = "hk" if codes and all(code.endswith(".HK") for code in codes) else "us"
            engine = GlobalEquityEngine(config, market=market)
        metrics = engine.run_backtest(
            config,
            loader,
            signal_class(),
            root,
            bars_per_year=252,
        )
    finally:
        if source == "local":
            from codex_trading.market_data.loaders import local

            assert previous is not None and bridge_path is not None
            local._CONFIG_PATH = previous
            bridge_path.unlink(missing_ok=True)
    return metrics


def run_backtest_directory(run_dir: Path, *, timeout: float = 300) -> dict[str, Any]:
    """Execute generated strategy code in a resource-bounded child process."""
    root = run_dir.resolve()
    # Validate before spawning so syntax/security errors remain precise and cheap.
    signal_path = root / "code" / "signal_engine.py"
    if not signal_path.is_file():
        raise FileNotFoundError(signal_path)
    validate_signal_source(signal_path)
    environment = {
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LC_ALL": os.environ.get("LC_ALL", "C.UTF-8"),
    }
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-m", "codex_trading.backtest.worker", str(root)],
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            close_fds=True,
            preexec_fn=_resource_limits if os.name == "posix" else None,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"backtest exceeded {timeout:g}s execution limit") from exc
    result_line = next(
        (
            line
            for line in reversed(completed.stdout.splitlines())
            if line.startswith(_RESULT_PREFIX)
        ),
        None,
    )
    if result_line is None:
        detail = completed.stderr.strip()[-2000:] or completed.stdout.strip()[-2000:]
        raise RuntimeError(
            f"isolated backtest worker failed with exit code {completed.returncode}: {detail}"
        )
    payload = json.loads(result_line.removeprefix(_RESULT_PREFIX))
    if payload.get("status") == "error":
        error_type = payload.get("type", "RuntimeError")
        message = str(payload.get("error", "isolated backtest failed"))
        errors = {
            "FileNotFoundError": FileNotFoundError,
            "ImportError": ImportError,
            "NotImplementedError": NotImplementedError,
            "TypeError": TypeError,
            "ValueError": ValueError,
        }
        raise errors.get(error_type, RuntimeError)(message)
    return payload["metrics"]


def _resource_limits() -> None:
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (300, 300))
    resource.setrlimit(resource.RLIMIT_FSIZE, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))


def run_backtest_json(run_dir: Path) -> str:
    return json.dumps(
        run_backtest_directory(run_dir),
        ensure_ascii=False,
        allow_nan=False,
    )
