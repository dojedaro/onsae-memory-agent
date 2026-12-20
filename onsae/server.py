"""HTTP API for the live version. One conversation, on this computer only.

python -m onsae.server      then open http://127.0.0.1:8777/?live
"""

from __future__ import annotations

import threading
from datetime import date, timedelta
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import Onsae
from .llm import LLM, ClaudeCLI, LLMError

WEB = Path(__file__).resolve().parents[1] / "web"


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class Skip(BaseModel):
    days: int = Field(ge=1, le=365)


def create_app(llm: LLM | None = None, today: date | None = None) -> FastAPI:
    app = FastAPI(title="Onsae")
    model, start = llm or ClaudeCLI(), today or date.today()
    box = {"agent": Onsae(model, start)}
    lock = threading.Lock()  # turns change shared state, so they run one at a time

    def guarded(work):
        with lock:
            try:
                return work(box["agent"])
            except LLMError as e:
                raise HTTPException(502, f"The model did not answer: {e}") from e

    @app.get("/api/state")
    def state() -> dict:
        return box["agent"].state()

    @app.post("/api/open")
    def open_chat() -> dict:
        return guarded(lambda a: a.open())

    @app.post("/api/message")
    def message(body: Message) -> dict:
        return guarded(lambda a: a.turn(body.text.strip()))

    @app.post("/api/skip")
    def skip(body: Skip) -> dict:
        def work(a: Onsae) -> dict:
            a.next_day(a.today + timedelta(days=body.days))
            return a.state()

        return guarded(work)

    @app.post("/api/reset")
    def reset() -> dict:
        with lock:
            box["agent"] = Onsae(model, start)
            return box["agent"].state()

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8777)
