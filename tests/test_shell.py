"""
Tests for the Shell module.

Run unit tests (no device required):
    python -m pytest tests/test_shell.py -v -m "not integration"

Run integration tests (requires a connected ADB device):
    python -m pytest tests/test_shell.py -v -m integration
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.core.adb_client import ADBError

client = TestClient(app)


# ================================================================== #
# UNIT TESTS — /shell/execute (mocked ADB)                           #
# ================================================================== #

class TestShellExecute:

    @patch("backend.modules.shell.router.device_manager")
    def test_execute_returns_output(self, mock_dm):
        """execute returns the command output and serial."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell_async = AsyncMock(return_value="uid=0(root)\n")
        mock_dm.get_client.return_value = mock_client

        resp = client.post("/api/shell/execute", json={
            "command": "id",
            "serial": "emulator-5554",
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["output"] == "uid=0(root)\n"
        assert data["serial"] == "emulator-5554"
        assert data["command"] == "id"

    @patch("backend.modules.shell.router.device_manager")
    def test_execute_no_device_returns_400(self, mock_dm):
        """execute with no active device returns HTTP 400."""
        mock_dm.get_client.side_effect = ADBError("No device selected.")

        resp = client.post("/api/shell/execute", json={"command": "id"})
        assert resp.status_code == 400

    @patch("backend.modules.shell.router.device_manager")
    def test_execute_uses_active_device_when_serial_omitted(self, mock_dm):
        """execute without serial calls get_client(None) — uses active device."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell_async = AsyncMock(return_value="ok\n")
        mock_dm.get_client.return_value = mock_client

        resp = client.post("/api/shell/execute", json={"command": "echo ok"})

        assert resp.status_code == 200
        mock_dm.get_client.assert_called_once_with(None)

    @patch("backend.modules.shell.router.device_manager")
    def test_execute_adb_error_returns_500(self, mock_dm):
        """ADBError during command execution returns HTTP 500."""
        mock_client = MagicMock()
        mock_client.shell_async = AsyncMock(side_effect=ADBError("timeout"))
        mock_dm.get_client.return_value = mock_client

        resp = client.post("/api/shell/execute", json={"command": "hang"})
        assert resp.status_code == 500

    @patch("backend.modules.shell.router.device_manager")
    def test_execute_custom_timeout_accepted(self, mock_dm):
        """execute accepts a custom timeout value."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell_async = AsyncMock(return_value="done\n")
        mock_dm.get_client.return_value = mock_client

        resp = client.post("/api/shell/execute", json={
            "command": "sleep 5",
            "timeout": 60,
        })
        assert resp.status_code == 200


# ================================================================== #
# UNIT TESTS — dependency checker                                     #
# ================================================================== #

class TestDependencyChecker:

    def test_check_passes_when_adb_found(self):
        """check_dependencies does not exit when adb is in PATH."""
        with patch("backend.core.dependencies.shutil.which", return_value="/usr/bin/adb"):
            from backend.core.dependencies import check_dependencies
            # should not raise SystemExit
            check_dependencies()

    def test_check_exits_when_adb_missing(self):
        """check_dependencies calls sys.exit when adb is not found."""
        with patch("backend.core.dependencies.shutil.which", return_value=None):
            with pytest.raises(SystemExit):
                from backend.core.dependencies import check_dependencies
                check_dependencies()


# ================================================================== #
# INTEGRATION TESTS — require a physical or emulated ADB device      #
# ================================================================== #

@pytest.mark.integration
class TestShellIntegration:

    def test_execute_id_command(self):
        """Run 'id' on a real device via /shell/execute."""
        from backend.core.device_manager import device_manager
        devices = device_manager.refresh()
        assert devices, "No ADB device found"

        serial = devices[0]["serial"]
        device_manager.set_active(serial)

        resp = client.post("/api/shell/execute", json={"command": "id"})
        assert resp.status_code == 200
        assert "uid=" in resp.json()["output"]

    def test_execute_getprop(self):
        """Run getprop on a real device and verify non-empty output."""
        from backend.core.device_manager import device_manager
        devices = device_manager.refresh()
        assert devices

        serial = devices[0]["serial"]
        device_manager.set_active(serial)

        resp = client.post("/api/shell/execute", json={
            "command": "getprop ro.product.model"
        })
        assert resp.status_code == 200
        assert resp.json()["output"].strip() != ""
