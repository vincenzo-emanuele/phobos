"""
ADB Client — wrapper around adbutils + adb subprocess calls.

Responsibilities:
- Execute shell commands on a specific device (by serial)
- Push / pull files
- Forward TCP ports
- Retrieve device properties
"""

import asyncio
from pathlib import Path

import adbutils


class ADBError(Exception):
    pass


class ADBClient:
    def __init__(self, serial: str):
        self.serial = serial
        self._adb = adbutils.AdbClient(host="127.0.0.1", port=5037)

    # ------------------------------------------------------------------ #
    # Device handle                                                        #
    # ------------------------------------------------------------------ #

    def _device(self) -> adbutils.AdbDevice:
        try:
            return self._adb.device(self.serial)
        except Exception as e:
            raise ADBError(f"Device {self.serial} unreachable: {e}")

    # ------------------------------------------------------------------ #
    # Shell                                                                #
    # ------------------------------------------------------------------ #

    def shell(self, cmd: str, timeout: int = 30) -> str:
        """Run a shell command and return stdout as a string."""
        try:
            return self._device().shell(cmd, timeout=timeout)
        except Exception as e:
            raise ADBError(f"shell({cmd!r}) failed: {e}")

    async def shell_async(self, cmd: str, timeout: int = 30) -> str:
        """Async version of shell(); runs in a thread pool executor."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.shell, cmd, timeout)

    # ------------------------------------------------------------------ #
    # File transfer                                                        #
    # ------------------------------------------------------------------ #

    def push(self, local_path: Path, remote_path: str) -> None:
        """Push a local file to the device."""
        try:
            self._device().sync.push(str(local_path), remote_path)
        except Exception as e:
            raise ADBError(f"push({local_path} -> {remote_path}) failed: {e}")

    def pull(self, remote_path: str, local_path: Path) -> None:
        """Pull a file from the device to a local path."""
        try:
            self._device().sync.pull(remote_path, str(local_path))
        except Exception as e:
            raise ADBError(f"pull({remote_path} -> {local_path}) failed: {e}")

    async def pull_async(self, remote_path: str, local_path: Path) -> None:
        """Async version of pull()."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self.pull, remote_path, local_path)

    # ------------------------------------------------------------------ #
    # Device properties                                                    #
    # ------------------------------------------------------------------ #

    def get_prop(self, prop: str) -> str:
        """Read a system property via getprop."""
        return self.shell(f"getprop {prop}").strip()

    def device_info(self) -> dict:
        """Return a summary dict of device properties."""
        return {
            "serial": self.serial,
            "model": self.get_prop("ro.product.model"),
            "android_version": self.get_prop("ro.build.version.release"),
            "sdk": self.get_prop("ro.build.version.sdk"),
            "arch": self.get_prop("ro.product.cpu.abi"),
            "rooted": self._is_rooted(),
        }

    def _is_rooted(self) -> bool:
        """Heuristic root check: look for 'su' binary on PATH."""
        out = self.shell("which su").strip()
        return bool(out and "not found" not in out)

    # ------------------------------------------------------------------ #
    # Port forwarding                                                      #
    # ------------------------------------------------------------------ #

    def forward(self, local_port: int, remote_port: int) -> None:
        """Forward a local TCP port to a remote port on the device."""
        try:
            self._device().forward(f"tcp:{local_port}", f"tcp:{remote_port}")
        except Exception as e:
            raise ADBError(f"forward {local_port}->{remote_port} failed: {e}")

    def remove_forward(self, local_port: int) -> None:
        """Remove an existing TCP port forward."""
        try:
            self._device().forward_remove(f"tcp:{local_port}")
        except Exception as e:
            raise ADBError(f"remove_forward {local_port} failed: {e}")
