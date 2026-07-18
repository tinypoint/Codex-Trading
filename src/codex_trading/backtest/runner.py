from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

from codex_trading.backtest.engines.china_a import ChinaAEngine
from codex_trading.backtest.engines.crypto import CryptoEngine
from codex_trading.backtest.engines.global_equity import GlobalEquityEngine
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


def validate_signal_source(path: Path) -> None:
    """Reject generated strategy code with direct I/O or process/network access."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots = {alias.name.split(".", 1)[0] for alias in node.names}
            forbidden = roots & _FORBIDDEN_IMPORTS
            if forbidden:
                raise ValueError(f"signal engine imports forbidden module: {sorted(forbidden)[0]}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".", 1)[0]
            if root in _FORBIDDEN_IMPORTS:
                raise ValueError(f"signal engine imports forbidden module: {root}")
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


def run_backtest_directory(run_dir: Path) -> dict[str, Any]:
    """Run a baseline-compatible local US/HK equity backtest directory."""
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
    if config.get("source") != "local":
        raise NotImplementedError("the first migrated runner slice accepts source='local' only")
    bridge = config.get("data_bridge")
    if not isinstance(bridge, dict):
        raise ValueError("local runner requires config.data_bridge")
    bridge_path = root / ".data-bridge.yaml"
    import yaml

    bridge_path.write_text(
        yaml.safe_dump(bridge),
        encoding="utf-8",
    )
    from codex_trading.market_data.loaders import local

    previous = local._CONFIG_PATH
    local._CONFIG_PATH = bridge_path
    try:
        signal_module = _load_signal_module(signal_path)
        signal_class = getattr(signal_module, "SignalEngine", None)
        if signal_class is None:
            raise TypeError("signal_engine.py must define SignalEngine")
        codes = config.get("codes", [])
        if codes and all(code.endswith((".SZ", ".SH", ".BJ")) for code in codes):
            engine = ChinaAEngine(config)
        elif codes and all(code.endswith("-USDT") for code in codes):
            engine = CryptoEngine(config)
        else:
            market = "hk" if codes and all(code.endswith(".HK") for code in codes) else "us"
            engine = GlobalEquityEngine(config, market=market)
        metrics = engine.run_backtest(
            config,
            LocalLoader(),
            signal_class(),
            root,
            bars_per_year=252,
        )
    finally:
        local._CONFIG_PATH = previous
        bridge_path.unlink(missing_ok=True)
    return metrics


def run_backtest_json(run_dir: Path) -> str:
    return json.dumps(
        run_backtest_directory(run_dir),
        ensure_ascii=False,
        allow_nan=False,
    )
