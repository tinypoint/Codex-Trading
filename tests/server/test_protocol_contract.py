from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest


def test_installed_codex_app_server_exposes_required_protocol(tmp_path: Path) -> None:
    codex = shutil.which("codex")
    if codex is None:
        pytest.skip("Codex CLI is not installed")
    schema_dir = tmp_path / "schema"
    completed = subprocess.run(
        [codex, "app-server", "generate-json-schema", "--out", str(schema_dir)],
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    requests = json.loads((schema_dir / "ClientRequest.json").read_text())
    methods = {variant["properties"]["method"]["enum"][0] for variant in requests["oneOf"]}
    contract = json.loads(Path(__file__).with_name("protocol_contract.json").read_text())
    missing = set(contract["client_methods"]) - methods
    assert not missing, (
        "Codex app-server protocol drift; missing client methods: "
        f"{sorted(missing)}"
    )
    server_requests = json.loads((schema_dir / "ServerRequest.json").read_text())
    request_methods = {
        variant["properties"]["method"]["enum"][0] for variant in server_requests["oneOf"]
    }
    missing_requests = set(contract["server_approval_methods"]) - request_methods
    assert not missing_requests, (
        "Codex app-server approval request drift; missing methods: "
        f"{sorted(missing_requests)}"
    )
    notifications = json.loads((schema_dir / "ServerNotification.json").read_text())
    notification_methods = {
        variant["properties"]["method"]["enum"][0] for variant in notifications["oneOf"]
    }
    missing_notifications = set(contract["notifications"]) - notification_methods
    assert not missing_notifications, (
        "Codex app-server notification drift; missing methods: "
        f"{sorted(missing_notifications)}"
    )
    command_response = json.loads(
        (schema_dir / "CommandExecutionRequestApprovalResponse.json").read_text()
    )
    modern_decisions = {
        option["enum"][0]
        for option in command_response["definitions"]["CommandExecutionApprovalDecision"]["oneOf"]
        if "enum" in option
    }
    missing_decisions = set(contract["approval_decisions"]) - modern_decisions
    assert not missing_decisions, (
        "Codex app-server approval protocol drift; missing decisions: "
        f"{sorted(missing_decisions)}"
    )
    steer = json.loads((schema_dir / "v2" / "TurnSteerParams.json").read_text())
    assert {"expectedTurnId", "input", "threadId"} == set(steer["required"])
