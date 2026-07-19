from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from codex_trading import __version__

from .alpha import AlphaJobManager
from .api.alpha import router as alpha_router
from .api.approvals import router as approvals_router
from .api.health import router as health_router
from .api.research import router as research_router
from .api.runs import router as runs_router
from .api.sessions import router as sessions_router
from .api.trading import router as trading_router
from .codex.client import CodexClient
from .codex.process import CodexAppServer
from .lifespan import lifespan
from .settings import ServerSettings


class SpaStaticFiles(StaticFiles):
    """Serve Vite assets and use index.html only for browser navigation."""

    async def get_response(self, path: str, scope: dict[str, Any]) -> Response:
        try:
            response = await super().get_response(path, scope)
            if response.status_code != 404:
                return response
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
        headers = dict(scope.get("headers") or [])
        if b"text/html" not in headers.get(b"accept", b""):
            raise StarletteHTTPException(status_code=404)
        index = Path(self.directory) / "index.html"  # type: ignore[arg-type]
        if not index.is_file():
            raise StarletteHTTPException(status_code=404)
        return FileResponse(index)


def create_app(
    *,
    settings: ServerSettings | None = None,
    codex: CodexAppServer | Any | None = None,
) -> FastAPI:
    settings = settings or ServerSettings.from_environment()
    owns_codex = codex is None
    if codex is None:
        codex = CodexAppServer(
            command=settings.codex_command,
            repository_root=settings.repository_root,
            codex_home=settings.codex_home,
            request_timeout=settings.rpc_timeout_seconds,
            approval_timeout=settings.approval_timeout_seconds,
            event_buffer_size=settings.event_buffer_size,
            runs_root=settings.runs_dir or settings.repository_root / "runs",
        )
    app = FastAPI(title="Codex-Trading", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.codex = codex
    app.state.codex_client = CodexClient(codex)
    app.state.owns_codex = owns_codex
    app.state.alpha_jobs = AlphaJobManager()

    @app.middleware("http")
    async def require_loopback_client(request: Request, call_next: Any) -> Response:
        client = request.client
        try:
            is_loopback = client is not None and ipaddress.ip_address(client.host).is_loopback
        except ValueError:
            is_loopback = False
        if not is_loopback:
            return JSONResponse(
                status_code=403,
                content={"detail": "remote HTTP access is disabled until authentication exists"},
            )
        return await call_next(request)

    app.include_router(health_router)
    app.include_router(alpha_router)
    app.include_router(research_router)
    app.include_router(runs_router)
    app.include_router(trading_router)
    app.include_router(approvals_router)
    app.include_router(sessions_router)
    if settings.frontend_dist.is_dir():
        app.mount("/", SpaStaticFiles(directory=settings.frontend_dist, html=True), name="web-ui")
    return app
