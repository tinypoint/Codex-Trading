#!/usr/bin/env python3
"""Install the built wheel into a clean venv and smoke the packaged SPA server."""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    wheel = args.wheel.resolve()
    if not wheel.is_file():
        parser.error(f"wheel does not exist: {wheel}")
    with tempfile.TemporaryDirectory(prefix="codex-trading-wheel-") as raw:
        root = Path(raw)
        venv = root / ".venv"
        subprocess.run(["uv", "venv", str(venv)], check=True)
        python = venv / "bin" / "python"
        subprocess.run(["uv", "pip", "install", "--python", str(python), str(wheel)], check=True)
        env = os.environ.copy()
        fake_server = Path(__file__).resolve().parents[1] / "tests/e2e/fake_app_server.py"
        env.update(
            {
                "CODEX_HOME": str(root / ".codex"),
                "CODEX_TRADING_ROOT": str(root),
                "CODEX_TRADING_CODEX_COMMAND": f"{python} {fake_server}",
            }
        )
        process = subprocess.Popen(
            [str(venv / "bin" / "codex-trading"), "serve", "--port", "18902"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            for _ in range(100):
                try:
                    with urllib.request.urlopen("http://127.0.0.1:18902/", timeout=0.2) as response:
                        body = response.read()
                    if response.status == 200 and b'<div id="root"></div>' in body:
                        print("isolated wheel install and packaged SPA smoke: ok")
                        return 0
                except OSError:
                    time.sleep(0.1)
            raise RuntimeError("packaged server did not become ready")
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
