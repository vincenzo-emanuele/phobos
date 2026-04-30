"""
Proxy Module — configure and manage Wi-Fi proxy settings on the target device.

The proxy is set at the Android system level via 'adb shell settings',
which affects all Wi-Fi connections on the device.

Endpoints:
  GET    /proxy/status   current proxy configuration on the device
  POST   /proxy/set      set proxy host and port
  DELETE /proxy          remove the proxy
  GET    /proxy/check    verify the device can reach the proxy host
"""

import socket
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core.adb_client import ADBError
from backend.core.device_manager import device_manager

router = APIRouter(prefix="/proxy", tags=["proxy"])


# ------------------------------------------------------------------ #
# Models                                                               #
# ------------------------------------------------------------------ #

class ProxySetRequest(BaseModel):
    host: str = Field(..., description="Proxy host (IP or hostname of the Burp machine)")
    port: int = Field(8080, ge=1, le=65535, description="Proxy port")
    serial: Optional[str] = None


class ProxyStatusResponse(BaseModel):
    serial: str
    host: Optional[str]
    port: Optional[int]
    active: bool


class ProxyCheckResponse(BaseModel):
    serial: str
    host: str
    port: int
    reachable: bool
    error: Optional[str] = None


# ------------------------------------------------------------------ #
# Helpers                                                              #
# ------------------------------------------------------------------ #

def _get_proxy_settings(serial: Optional[str]) -> tuple[str, Optional[str], Optional[int]]:
    """
    Read current proxy settings from the device.
    Returns (serial, host_or_None, port_or_None).
    """
    client = device_manager.get_client(serial)

    raw_host = client.shell("settings get global http_proxy").strip()
    raw_host = None if raw_host in ("null", "", "[::]") else raw_host

    host = None
    port = None

    if raw_host and ":" in raw_host:
        parts = raw_host.rsplit(":", 1)
        host = parts[0]
        try:
            port = int(parts[1])
        except ValueError:
            host = raw_host
    elif raw_host:
        host = raw_host

    return client.serial, host, port


def _check_tcp_reachable(host: str, port: int, timeout: int = 5) -> tuple[bool, Optional[str]]:
    """
    Check if host:port is reachable via a TCP connection attempt.
    Returns (reachable, error_message_or_None).
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, None
    except socket.timeout:
        return False, f"connection to {host}:{port} timed out"
    except ConnectionRefusedError:
        return False, f"connection refused on {host}:{port}"
    except OSError as e:
        return False, str(e)


# ------------------------------------------------------------------ #
# Endpoints                                                            #
# ------------------------------------------------------------------ #

@router.get("/status", response_model=ProxyStatusResponse)
def proxy_status(serial: Optional[str] = None):
    """Return the current proxy configuration on the device."""
    try:
        dev_serial, host, port = _get_proxy_settings(serial)
    except ADBError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ProxyStatusResponse(
        serial=dev_serial,
        host=host,
        port=port,
        active=host is not None,
    )


@router.post("/set", response_model=ProxyStatusResponse)
def proxy_set(req: ProxySetRequest):
    """
    Set the Wi-Fi proxy on the device.

    Android stores the proxy as 'host:port' in the global settings.
    This affects all Wi-Fi connections on the device.
    """
    try:
        client = device_manager.get_client(req.serial)
    except ADBError as e:
        raise HTTPException(status_code=400, detail=str(e))

    proxy_value = f"{req.host}:{req.port}"

    try:
        client.shell(f"settings put global http_proxy {proxy_value}")
    except ADBError as e:
        raise HTTPException(status_code=500, detail=str(e))

    # Verify the setting was applied correctly
    try:
        _, host, port = _get_proxy_settings(req.serial)
    except ADBError as e:
        raise HTTPException(status_code=500, detail=f"Proxy set but verification failed: {e}")

    return ProxyStatusResponse(
        serial=client.serial,
        host=host,
        port=port,
        active=host is not None,
    )


@router.delete("")
def proxy_remove(serial: Optional[str] = None):
    """Remove the proxy configuration from the device."""
    try:
        client = device_manager.get_client(serial)
    except ADBError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        # Setting to an empty string or ':0' clears the proxy on Android
        client.shell("settings put global http_proxy :0")
    except ADBError as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {"serial": client.serial, "proxy_removed": True}


@router.get("/check", response_model=ProxyCheckResponse)
def proxy_check(serial: Optional[str] = None):
    """
    Verify that the proxy host configured on the device is reachable
    from the machine running MAPT-Forge.

    Note: this checks connectivity from the server host, not from the
    device itself. If the device is on a different network segment,
    a successful check here does not guarantee the device can reach
    the proxy — but it confirms the proxy is up and listening.
    """
    try:
        dev_serial, host, port = _get_proxy_settings(serial)
    except ADBError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not host or not port:
        raise HTTPException(
            status_code=400,
            detail="No proxy configured on the device. Call /proxy/set first.",
        )

    reachable, error = _check_tcp_reachable(host, port)

    return ProxyCheckResponse(
        serial=dev_serial,
        host=host,
        port=port,
        reachable=reachable,
        error=error,
    )
