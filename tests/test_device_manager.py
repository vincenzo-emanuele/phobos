"""
Tests for DeviceManager and ADBClient.

Run all unit tests (no physical device required):
    cd mapt-forge
    python -m pytest tests/test_device_manager.py -v -m "not integration"

Run integration tests (requires a connected ADB device or running emulator):
    python -m pytest tests/test_device_manager.py -v -m integration
"""

from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.core.device_manager import DeviceManager
from backend.core.adb_client import ADBClient, ADBError

client = TestClient(app)


# ================================================================== #
# UNIT TESTS — DeviceManager (mocked ADB, no physical device)        #
# ================================================================== #

class TestDeviceManagerUnit:

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_refresh_empty(self, mock_adb_cls):
        """Refresh with no devices returns an empty list."""
        mock_adb = MagicMock()
        mock_adb.device_list.return_value = []
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        assert dm.refresh() == []

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_refresh_usb_device(self, mock_adb_cls):
        """Refresh with one USB device returns transport=usb."""
        mock_device = MagicMock()
        mock_device.serial = "emulator-5554"

        mock_adb = MagicMock()
        mock_adb.device_list.return_value = [mock_device]
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        with patch.object(ADBClient, "device_info", return_value={"model": "Pixel"}):
            devices = dm.refresh()

        assert len(devices) == 1
        assert devices[0]["serial"] == "emulator-5554"
        assert devices[0]["transport"] == "usb"

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_refresh_tcp_device(self, mock_adb_cls):
        """Device with host:port serial is classified as tcpip."""
        mock_device = MagicMock()
        mock_device.serial = "192.168.1.50:5555"

        mock_adb = MagicMock()
        mock_adb.device_list.return_value = [mock_device]
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        with patch.object(ADBClient, "device_info", return_value={}):
            devices = dm.refresh()

        assert devices[0]["transport"] == "tcpip"

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_set_active_unknown_serial_raises(self, mock_adb_cls):
        """set_active with an unknown serial must raise ADBError."""
        mock_adb = MagicMock()
        mock_adb.device_list.return_value = []
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        dm.refresh()
        with pytest.raises(ADBError):
            dm.set_active("ghost-serial")

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_set_and_get_active(self, mock_adb_cls):
        """set_active then get_active_serial returns the same serial."""
        mock_device = MagicMock()
        mock_device.serial = "emulator-5554"

        mock_adb = MagicMock()
        mock_adb.device_list.return_value = [mock_device]
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        with patch.object(ADBClient, "device_info", return_value={}):
            dm.refresh()
        dm.set_active("emulator-5554")

        assert dm.get_active_serial() == "emulator-5554"

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_get_client_no_active_raises(self, mock_adb_cls):
        """get_client with no active device must raise ADBError."""
        mock_adb_cls.return_value = MagicMock()
        dm = DeviceManager()
        with pytest.raises(ADBError):
            dm.get_client()

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_connect_tcp_adds_device(self, mock_adb_cls):
        """connect_tcp registers the device in the internal registry."""
        mock_adb = MagicMock()
        mock_adb.connect.return_value = "connected to 10.0.0.1:5555"
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        result = dm.connect_tcp("10.0.0.1", 5555)

        assert result["serial"] == "10.0.0.1:5555"
        assert "10.0.0.1:5555" in dm._devices

    @patch("backend.core.device_manager.adbutils.AdbClient")
    def test_active_cleared_after_disconnect(self, mock_adb_cls):
        """Active device is reset to None after disconnect_tcp."""
        mock_adb = MagicMock()
        mock_adb.connect.return_value = "connected"
        mock_adb.disconnect.return_value = None
        mock_adb_cls.return_value = mock_adb

        dm = DeviceManager()
        dm.connect_tcp("10.0.0.1", 5555)
        dm._active_serial = "10.0.0.1:5555"
        dm.disconnect_tcp("10.0.0.1:5555")

        assert dm.get_active_serial() is None


# ================================================================== #
# UNIT TESTS — REST API (FastAPI TestClient, no physical device)     #
# ================================================================== #

class TestDeviceAPI:

    def test_health_endpoint(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_get_devices_returns_list(self):
        resp = client.get("/api/devices")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    @patch("backend.modules.device_router.device_manager.refresh")
    def test_refresh_endpoint(self, mock_refresh):
        mock_refresh.return_value = []
        resp = client.post("/api/devices/refresh")
        assert resp.status_code == 200
        assert "devices" in resp.json()

    @patch("backend.modules.device_router.device_manager.connect_tcp")
    def test_connect_endpoint(self, mock_connect):
        mock_connect.return_value = {"serial": "10.0.0.1:5555", "result": "connected"}
        resp = client.post("/api/devices/connect", json={"host": "10.0.0.1", "port": 5555})
        assert resp.status_code == 200
        assert resp.json()["serial"] == "10.0.0.1:5555"

    def test_active_device_not_found(self):
        resp = client.get("/api/devices/active")
        assert resp.status_code == 404

    @patch("backend.modules.device_router.device_manager.set_active")
    def test_set_active_endpoint(self, mock_set):
        mock_set.return_value = {"active": "emulator-5554"}
        resp = client.post("/api/devices/active", json={"serial": "emulator-5554"})
        assert resp.status_code == 200


# ================================================================== #
# INTEGRATION TESTS — require a physical or emulated ADB device      #
# ================================================================== #

@pytest.mark.integration
class TestDeviceIntegration:

    def test_real_refresh(self):
        """Refresh must find at least one real device."""
        dm = DeviceManager()
        devices = dm.refresh()
        assert len(devices) >= 1, "No ADB device found — connect a device or start an emulator"

    def test_real_device_info(self):
        """device_info must return valid fields on a real device."""
        dm = DeviceManager()
        devices = dm.refresh()
        assert devices, "No device found"

        adb = ADBClient(devices[0]["serial"])
        info = adb.device_info()

        assert info["serial"] == devices[0]["serial"]
        assert info["android_version"]
        assert info["sdk"]

    def test_real_shell(self):
        """Run 'id' on a real device and verify the output."""
        dm = DeviceManager()
        dm.refresh()
        devices = dm.list_devices()
        assert devices

        adb = ADBClient(devices[0]["serial"])
        out = adb.shell("id")
        assert "uid=" in out
