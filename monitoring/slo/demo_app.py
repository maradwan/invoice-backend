"""Stand-in backend for the SLO lab: real instrumentation, injected failures."""

import asyncio
import random

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from core.observability import setup_observability

app = FastAPI()
setup_observability(app)


@app.get("/demo")
async def demo(error: float = 0.0, slow: float = 0.0):
    """`error` and `slow` are the probabilities (0-1) of a 500 or a 4s response."""
    await asyncio.sleep(4 if random.random() < slow else 0.05)
    if random.random() < error:
        return JSONResponse({"detail": "injected failure"}, status_code=500)
    return {"status": "ok"}
