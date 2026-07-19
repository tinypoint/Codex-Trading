from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    codex = app.state.codex
    if app.state.owns_codex:
        await codex.start()
    try:
        yield
    finally:
        await app.state.alpha_jobs.shutdown()
        if app.state.owns_codex:
            await codex.stop()
