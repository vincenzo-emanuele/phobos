"""
Device Manager Router — REST API for device management.

Endpoints:
  GET  /devices                    list known devices
  POST /devices/refresh            re-discover ADB devices
  POST /devices/connect            connect via TCP/IP
  POST /devices/disconnect/{serial} disconnect a TCP/IP device
  POST /devices/active             set the active device
  GET  /devices/active             get active device info
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from backend.core.device_manager import device_manager
from backend.core.adb_client import ADBError

router = APIRouter(prefix="/devices", tags=["devices"])


class ConnectRequest(BaseModel):
    host: str
    port: int = 5555


class SetActiveRequest(BaseModel):
    serial: str


def _raise_http(e: ADBError):
    raise HTTPException(status_code=400, detail=str(e))


@router.get("")
def list_devices():
    """List all devices currently known to the device manager."""
    return device_manager.list_devices()


@router.post("/refresh")
def refresh_devices():
    """Re-discover ADB-visible devices (USB + already-connected TCP/IP)."""
    try:
        devices = device_manager.refresh()
        return {"devices": devices, "count": len(devices)}
    except ADBError as e:
        _raise_http(e)


@router.post("/connect")
def connect_device(req: ConnectRequest):
    """Connect a device via TCP/IP (emulator, Corellium, remote device)."""
    try:
        return device_manager.connect_tcp(req.host, req.port)
    except ADBError as e:
        _raise_http(e)


@router.post("/disconnect/{serial:path}")
def disconnect_device(serial: str):
    """Disconnect a TCP/IP device."""
    try:
        return device_manager.disconnect_tcp(serial)
    except ADBError as e:
        _raise_http(e)


@router.post("/active")
def set_active_device(req: SetActiveRequest):
    """Set the active device used by default across all modules."""
    try:
        return device_manager.set_active(req.serial)
    except ADBError as e:
        _raise_http(e)


@router.get("/active")
def get_active_device():
    """Return full info for the currently active device."""
    serial = device_manager.get_active_serial()
    if not serial:
        raise HTTPException(status_code=404, detail="No active device selected.")
    try:
        client = device_manager.get_client()
        return client.device_info()
    except ADBError as e:
        _raise_http(e)
