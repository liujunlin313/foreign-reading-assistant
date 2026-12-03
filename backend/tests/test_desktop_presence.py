import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import presence


def test_all_reader_tabs_extend_the_same_idle_window(tmp_path, monkeypatch, db):
    import app.main as main
    from app.core.database import get_db

    marker = tmp_path / "heartbeat"
    monkeypatch.setattr(presence, "MARKER", marker)
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setitem(main.app.dependency_overrides, get_db, lambda: db)
    url = "/api/v1/system/presence"
    with TestClient(main.app) as desktop, TestClient(main.app) as phone:
        assert desktop.post(url, headers={"X-Reader-Page": "1"}).status_code == 204
        os.utime(marker, (100, 100))
        assert presence.idle_seconds() >= 180
        assert phone.post(url, headers={"X-Reader-Page": "1"}).status_code == 204
        assert presence.idle_seconds() < 5
        assert phone.post(url, headers={"X-Reader-Page": "1", "Origin": "https://elsewhere.example"}).status_code == 403
        assert desktop.post(url).status_code == 400


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell desktop launcher")
def test_windows_worker_owns_shutdown_and_preserves_shared_mode(tmp_path):
    root = Path(__file__).resolve().parents[2]
    (tmp_path / "deploy").mkdir()
    shutil.copy(root / "deploy/reader.ps1", tmp_path / "deploy/reader.ps1")
    shutil.copy(root / "run.ps1", tmp_path / "run.ps1")
    state = tmp_path / ".reader-local"
    state.mkdir()
    (state / "deepseek-api-key.txt").write_text("fixture-reader-key", encoding="utf-8")
    # Run the real startup and watchdog scripts against a disposable Compose stand-in.
    script = r"""
$ErrorActionPreference='Stop'
$env:DEEPSEEK_API_KEY = 'outer-key'
$global:stops = 0
$global:age = 179
$global:opened = ''
function global:Get-NetIPAddress { return '127.0.0.1' }
function global:Start-Process { param($FilePath) $global:opened = $FilePath }
function global:Start-Sleep { $global:age = $global:age + 1 }
function global:docker {
    $global:LASTEXITCODE=0
    if ($args[0] -eq 'info') { return 'linux' }
    if ($args -contains 'up' -and $env:DEEPSEEK_API_KEY -ne 'fixture-reader-key') { throw 'Missing local key' }
    if ($args -contains 'ps') { return 'test-web' }
    if ($args -contains 'stop') { $global:stops++; return }
    if ($args -contains 'app.core.presence' -and $args -notcontains '--reset') { return $global:age }
}
$id = [Guid]::NewGuid()
& .\run.ps1 -BackgroundSession $id -LocalOnly
if ($global:stops -ne 1 -or !$global:opened -or $env:DEEPSEEK_API_KEY -ne 'outer-key') { throw 'Bad desktop lifecycle' }
$id = [Guid]::NewGuid()
& .\deploy\reader.ps1 start -LocalOnly -DesktopSession $id
$global:age = 179
if ((& .\deploy\reader.ps1 desktop-idle -DesktopSession $id) -ne 'active') { throw 'Stopped too early' }
& .\deploy\reader.ps1 start -LocalOnly
if ((& .\deploy\reader.ps1 desktop-idle -DesktopSession $id) -ne 'released') { throw 'Shared start was not respected' }
if ($global:stops -ne 1) { throw 'Stopped an unrelated deployment' }
"""
    check = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                           cwd=tmp_path, capture_output=True, timeout=45)
    assert b"fixture-reader-key" not in check.stdout
    assert check.returncode == 0, (check.stdout + check.stderr).decode(errors="replace")
