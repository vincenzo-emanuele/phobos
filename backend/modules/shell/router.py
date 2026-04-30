"""
Shell Module — interactive ADB shell via WebSocket + single command execution.

Endpoints:
  WS   /shell/ws/{serial}   interactive shell session (bidirectional)
  WS   /shell/ws            interactive shell on the active device
  POST /shell/execute        run a single command and return output
"""

import asyncio
import subprocess
from typing import Optional

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from backend.core.adb_client import ADBError
from backend.core.device_manager import device_manager

router = APIRouter(prefix="/shell", tags=["shell"])


# ------------------------------------------------------------------ #
# Models                                                               #
# ------------------------------------------------------------------ #

class ExecuteRequest(BaseModel):
    command: str
    serial: Optional[str] = None  # if None, uses the active device
    timeout: int = 30


class ExecuteResponse(BaseModel):
    serial: str
    command: str
    output: str
    exit_code: int


# ------------------------------------------------------------------ #
# Single command execution                                             #
# ------------------------------------------------------------------ #

@router.post("/execute", response_model=ExecuteResponse)
async def execute_command(req: ExecuteRequest):
    """
    Run a single shell command on the target device and return output.
    Useful for quick actions and UI shortcut buttons.
    """
    try:
        client = device_manager.get_client(req.serial)
    except ADBError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        output = await client.shell_async(req.command, timeout=req.timeout)
        return ExecuteResponse(
            serial=client.serial,
            command=req.command,
            output=output,
            exit_code=0,
        )
    except ADBError as e:
        raise HTTPException(status_code=500, detail=str(e))


# ------------------------------------------------------------------ #
# Interactive WebSocket shell                                          #
# ------------------------------------------------------------------ #

async def _run_shell_session(websocket: WebSocket, serial: str) -> None:
    """
    Core WebSocket shell logic.

    Spawns 'adb -s <serial> shell' as a subprocess, then runs two
    concurrent tasks:
      - reader: forwards subprocess stdout -> WebSocket
      - writer: forwards WebSocket messages -> subprocess stdin
    """
    process = await asyncio.create_subprocess_exec(
        "adb", "-s", serial, "shell",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )

    await websocket.send_text(
        f"[mapt-forge] connected to {serial}\r\n"
    )

    async def reader():
        """Forward subprocess output to the WebSocket client."""
        while True:
            chunk = await process.stdout.read(1024)
            if not chunk:
                break
            await websocket.send_text(chunk.decode(errors="replace"))
        await websocket.send_text("\r\n[mapt-forge] shell session ended\r\n")

    async def writer():
        """Forward WebSocket input to the subprocess stdin."""
        while True:
            try:
                data = await websocket.receive_text()
            except WebSocketDisconnect:
                break
            if process.stdin and not process.stdin.is_closing():
                process.stdin.write(data.encode())
                await process.stdin.drain()

    reader_task = asyncio.create_task(reader())
    writer_task = asyncio.create_task(writer())

    # Wait until either task finishes (session ended or client disconnected)
    done, pending = await asyncio.wait(
        [reader_task, writer_task],
        return_when=asyncio.FIRST_COMPLETED,
    )

    for task in pending:
        task.cancel()

    if process.returncode is None:
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except asyncio.TimeoutError:
            process.kill()


@router.websocket("/ws/{serial}")
async def shell_ws_serial(websocket: WebSocket, serial: str):
    """Interactive shell WebSocket for a specific device serial."""
    await websocket.accept()
    try:
        await _run_shell_session(websocket, serial)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_text(f"\r\n[mapt-forge] error: {e}\r\n")
            await websocket.close()
        except Exception:
            pass


@router.websocket("/ws")
async def shell_ws_active(websocket: WebSocket):
    """Interactive shell WebSocket for the currently active device."""
    await websocket.accept()
    try:
        serial = device_manager.get_active_serial()
        if not serial:
            await websocket.send_text(
                "[mapt-forge] error: no active device selected\r\n"
            )
            await websocket.close()
            return
        await _run_shell_session(websocket, serial)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_text(f"\r\n[mapt-forge] error: {e}\r\n")
            await websocket.close()
        except Exception:
            pass
