"""
Device Manager — centralized registry for connected devices.

Handles:
- ADB device discovery (USB + TCP/IP)
- Connection to remote devices via host:port
- Active device selection (used as default by all modules)
- ADBClient factory for other modules
"""

from typing import Dict, List, Optional

import adbutils

from backend.core.adb_client import ADBClient, ADBError


class DeviceInfo:
    def __init__(self, serial: str, transport: str = "usb"):
        self.serial = serial
        self.transport = transport  # "usb" | "tcpip" | "remote"

    def to_dict(self) -> dict:
        return {"serial": self.serial, "transport": self.transport}


class DeviceManager:
    def __init__(self):
        self._adb = adbutils.AdbClient(host="127.0.0.1", port=5037)
        self._devices: Dict[str, DeviceInfo] = {}
        self._active_serial: Optional[str] = None

    # ------------------------------------------------------------------ #
    # Discovery                                                            #
    # ------------------------------------------------------------------ #

    def refresh(self) -> List[dict]:
        """Refresh the list of ADB-visible devices."""
        self._devices.clear()
        try:
            for d in self._adb.device_list():
                transport = "tcpip" if ":" in d.serial else "usb"
                self._devices[d.serial] = DeviceInfo(d.serial, transport)
        except Exception as e:
            raise ADBError(f"Cannot reach ADB daemon: {e}")

        # Reset active device if it has disappeared
        if self._active_serial and self._active_serial not in self._devices:
            self._active_serial = None

        return self.list_devices()

    def list_devices(self) -> List[dict]:
        """Return the current device list with enriched info."""
        result = []
        for serial, info in self._devices.items():
            entry = info.to_dict()
            entry["active"] = serial == self._active_serial
            try:
                client = ADBClient(serial)
                entry.update(client.device_info())
            except ADBError:
                entry["error"] = "device not responding"
            result.append(entry)
        return result

    # ------------------------------------------------------------------ #
    # TCP/IP connection                                                    #
    # ------------------------------------------------------------------ #

    def connect_tcp(self, host: str, port: int = 5555) -> dict:
        """Connect a device over TCP/IP (local or remote)."""
        try:
            result = self._adb.connect(f"{host}:{port}", timeout=10)
        except Exception as e:
            raise ADBError(f"connect {host}:{port} failed: {e}")

        serial = f"{host}:{port}"
        self._devices[serial] = DeviceInfo(serial, "tcpip")
        return {"serial": serial, "result": result}

    def disconnect_tcp(self, serial: str) -> dict:
        """Disconnect a TCP/IP device and remove it from the registry."""
        try:
            self._adb.disconnect(serial)
        except Exception as e:
            raise ADBError(f"disconnect {serial} failed: {e}")

        self._devices.pop(serial, None)
        if self._active_serial == serial:
            self._active_serial = None
        return {"serial": serial, "disconnected": True}

    # ------------------------------------------------------------------ #
    # Active device selection                                              #
    # ------------------------------------------------------------------ #

    def set_active(self, serial: str) -> dict:
        """Set the active device used by default across all modules."""
        if serial not in self._devices:
            raise ADBError(f"Device {serial} not in registry. Run refresh first.")
        self._active_serial = serial
        return {"active": serial}

    def get_active_serial(self) -> Optional[str]:
        return self._active_serial

    # ------------------------------------------------------------------ #
    # ADBClient factory                                                    #
    # ------------------------------------------------------------------ #

    def get_client(self, serial: Optional[str] = None) -> ADBClient:
        """
        Return an ADBClient for the given serial, or for the active
        device if serial is None.
        """
        target = serial or self._active_serial
        if not target:
            raise ADBError("No device selected. Set an active device first.")
        if target not in self._devices:
            raise ADBError(f"Device {target} not found. Run refresh.")
        return ADBClient(target)


# Singleton shared across all modules via dependency injection
device_manager = DeviceManager()
