"""
MAPT-Forge — Backend entrypoint.

Start the server with:
    uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.core.dependencies import check_dependencies
from backend.modules.device_router import router as device_router
from backend.modules.shell.router import router as shell_router
from backend.modules.proxy.router import router as proxy_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_dependencies()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Android Mobile Application Penetration Testing platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------ #
# Router registration — add each new module here                      #
# ------------------------------------------------------------------ #

app.include_router(device_router, prefix="/api")
app.include_router(shell_router,  prefix="/api")
app.include_router(proxy_router,  prefix="/api")
# app.include_router(cert_router,   prefix="/api")  # next module
# app.include_router(fs_router,     prefix="/api")
# app.include_router(frida_router,  prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "version": settings.app_version}
