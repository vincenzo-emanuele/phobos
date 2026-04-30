"""
Tests for the Proxy module.

Run unit tests (no device required):
    python -m pytest tests/test_proxy.py -v -m "not integration"

Run integration tests (requires a connected ADB device):
    python -m pytest tests/test_proxy.py -v -m integration
"""

from unittest.mock import MagicMock, patch
from typing import Optional

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.core.adb_client import ADBError

client = TestClient(app)


# ================================================================== #
# UNIT TESTS — /proxy/status                                          #
# ================================================================== #

class TestProxyStatus:

    @patch("backend.modules.proxy.router.device_manager")
    def test_status_no_proxy(self, mock_dm):
        """status returns active=False when no proxy is set."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = "null"
        mock_dm.get_client.return_value = mock_client

        resp = client.get("/api/proxy/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["active"] is False
        assert data["host"] is None
        assert data["port"] is None

    @patch("backend.modules.proxy.router.device_manager")
    def test_status_with_proxy(self, mock_dm):
        """status returns host and port when proxy is set."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = "192.168.1.100:8080"
        mock_dm.get_client.return_value = mock_client

        resp = client.get("/api/proxy/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["active"] is True
        assert data["host"] == "192.168.1.100"
        assert data["port"] == 8080

    @patch("backend.modules.proxy.router.device_manager")
    def test_status_no_device_returns_400(self, mock_dm):
        """status with no active device returns HTTP 400."""
        mock_dm.get_client.side_effect = ADBError("No device selected.")
        resp = client.get("/api/proxy/status")
        assert resp.status_code == 400


# ================================================================== #
# UNIT TESTS — /proxy/set                                             #
# ================================================================== #

class TestProxySet:

    @patch("backend.modules.proxy.router.device_manager")
    def test_set_proxy_success(self, mock_dm):
        """set writes the correct settings command and returns active=True."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        # First call: set proxy. Subsequent calls: verify proxy was applied.
        mock_client.shell.side_effect = [
            "",                         # settings put (no output)
            "10.0.0.5:8080",            # settings get (verification)
        ]
        mock_dm.get_client.return_value = mock_client

        resp = client.post("/api/proxy/set", json={
            "host": "10.0.0.5",
            "port": 8080,
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["active"] is True
        assert data["host"] == "10.0.0.5"
        assert data["port"] == 8080

    @patch("backend.modules.proxy.router.device_manager")
    def test_set_proxy_calls_correct_adb_command(self, mock_dm):
        """set calls 'settings put global http_proxy host:port'."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.side_effect = ["", "10.0.0.5:9090"]
        mock_dm.get_client.return_value = mock_client

        client.post("/api/proxy/set", json={"host": "10.0.0.5", "port": 9090})

        first_call = mock_client.shell.call_args_list[0]
        assert "settings put global http_proxy 10.0.0.5:9090" in first_call[0][0]

    @patch("backend.modules.proxy.router.device_manager")
    def test_set_proxy_no_device_returns_400(self, mock_dm):
        """set with no active device returns HTTP 400."""
        mock_dm.get_client.side_effect = ADBError("No device selected.")
        resp = client.post("/api/proxy/set", json={"host": "10.0.0.5", "port": 8080})
        assert resp.status_code == 400

    def test_set_proxy_invalid_port(self):
        """set with out-of-range port returns HTTP 422 (validation error)."""
        resp = client.post("/api/proxy/set", json={"host": "10.0.0.5", "port": 99999})
        assert resp.status_code == 422


# ================================================================== #
# UNIT TESTS — DELETE /proxy                                          #
# ================================================================== #

class TestProxyRemove:

    @patch("backend.modules.proxy.router.device_manager")
    def test_remove_proxy_success(self, mock_dm):
        """remove calls the correct adb command and returns proxy_removed=True."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = ""
        mock_dm.get_client.return_value = mock_client

        resp = client.delete("/api/proxy")
        assert resp.status_code == 200
        assert resp.json()["proxy_removed"] is True

    @patch("backend.modules.proxy.router.device_manager")
    def test_remove_calls_correct_adb_command(self, mock_dm):
        """remove writes ':0' to clear the proxy setting."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = ""
        mock_dm.get_client.return_value = mock_client

        client.delete("/api/proxy")

        call_arg = mock_client.shell.call_args[0][0]
        assert "http_proxy" in call_arg
        assert ":0" in call_arg

    @patch("backend.modules.proxy.router.device_manager")
    def test_remove_no_device_returns_400(self, mock_dm):
        """remove with no active device returns HTTP 400."""
        mock_dm.get_client.side_effect = ADBError("No device selected.")
        resp = client.delete("/api/proxy")
        assert resp.status_code == 400


# ================================================================== #
# UNIT TESTS — /proxy/check                                           #
# ================================================================== #

class TestProxyCheck:

    @patch("backend.modules.proxy.router._check_tcp_reachable")
    @patch("backend.modules.proxy.router.device_manager")
    def test_check_reachable(self, mock_dm, mock_tcp):
        """check returns reachable=True when TCP connection succeeds."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = "192.168.1.100:8080"
        mock_dm.get_client.return_value = mock_client
        mock_tcp.return_value = (True, None)

        resp = client.get("/api/proxy/check")
        assert resp.status_code == 200
        data = resp.json()
        assert data["reachable"] is True
        assert data["error"] is None

    @patch("backend.modules.proxy.router._check_tcp_reachable")
    @patch("backend.modules.proxy.router.device_manager")
    def test_check_not_reachable(self, mock_dm, mock_tcp):
        """check returns reachable=False with error message on failure."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = "192.168.1.100:8080"
        mock_dm.get_client.return_value = mock_client
        mock_tcp.return_value = (False, "connection refused on 192.168.1.100:8080")

        resp = client.get("/api/proxy/check")
        assert resp.status_code == 200
        data = resp.json()
        assert data["reachable"] is False
        assert "refused" in data["error"]

    @patch("backend.modules.proxy.router.device_manager")
    def test_check_no_proxy_configured_returns_400(self, mock_dm):
        """check returns HTTP 400 when no proxy is set on the device."""
        mock_client = MagicMock()
        mock_client.serial = "emulator-5554"
        mock_client.shell.return_value = "null"
        mock_dm.get_client.return_value = mock_client

        resp = client.get("/api/proxy/check")
        assert resp.status_code == 400


# ================================================================== #
# INTEGRATION TESTS — require a physical or emulated ADB device      #
# ================================================================== #

@pytest.mark.integration
class TestProxyIntegration:

    def _active_serial(self) -> str:
        from backend.core.device_manager import device_manager as dm
        devices = dm.refresh()
        assert devices, "No ADB device found"
        dm.set_active(devices[0]["serial"])
        return devices[0]["serial"]

    def test_status_returns_valid_response(self):
        """status endpoint responds without error on a real device."""
        self._active_serial()
        resp = client.get("/api/proxy/status")
        assert resp.status_code == 200
        assert "active" in resp.json()

    def test_set_and_remove_proxy(self):
        """set proxy then remove it — device state is restored."""
        self._active_serial()

        # Set proxy
        resp = client.post("/api/proxy/set", json={
            "host": "192.168.1.100",
            "port": 8080,
        })
        assert resp.status_code == 200
        assert resp.json()["active"] is True

        # Remove proxy
        resp = client.delete("/api/proxy")
        assert resp.status_code == 200
        assert resp.json()["proxy_removed"] is True

        # Verify it was actually removed
        resp = client.get("/api/proxy/status")
        assert resp.json()["active"] is False
