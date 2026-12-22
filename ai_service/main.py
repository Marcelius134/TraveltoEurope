"""EuropeTravel AI service, built with FastAPI.

Flask (app.py) serves the website and the map data. This small second
application, on its own port, does the one thing Flask should not: talk to the
AI provider. That keeps the API key on the server and out of the browser.

    browser  ->  Flask  /api/ai/...   ->  FastAPI  /parse, /explain  ->  AI provider

Run it from the project folder:

    python -m uvicorn ai_service.main:app --port 8000

Interactive API docs (made by FastAPI): http://127.0.0.1:8000/docs
"""
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

# Make the project root importable however uvicorn was started.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, HTTPException  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import ai_chat  # noqa: E402
import ai_core  # noqa: E402
from store import Store  # noqa: E402

app = FastAPI(
    title="EuropeTravel AI service",
    description="Turns a sentence into map filters and explains why a region fits.",
    version="1.0",
)


@lru_cache(maxsize=1)
def regions():
    return Store().regions


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=ai_core.MAX_TEXT_LENGTH)


class ExplainRequest(BaseModel):
    facts: dict
    lang: Literal["en", "tr"] = "en"


@app.get("/health")
def health():
    """Is the service up, and is an AI key set?"""
    config = ai_core.settings()
    return {"status": "ok", "llm_configured": ai_core.llm_configured(), "model": config["model"]}


@app.post("/parse")
def parse(request: ParseRequest):
    """A sentence in, filter choices out."""
    return ai_core.parse_sentence(request.text, regions())


@app.post("/explain")
def explain(request: ExplainRequest):
    """Facts about one region in, a short explanation out."""
    return ai_core.explain_region(request.facts, request.lang)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=ai_core.MAX_TEXT_LENGTH)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=40)
    choices: dict = {}
    asked: list[str] = Field(default=[], max_length=12)
    days: int | None = None


class PlanRequest(BaseModel):
    facts: dict
    days: int = Field(default=ai_chat.DEFAULT_DAYS, ge=1, le=ai_chat.MAX_DAYS)
    lang: Literal["en", "tr"] = "en"


@app.post("/chat")
def chat(request: ChatRequest):
    """One turn of the conversation: what the traveller said in, the assistant's answer out."""
    messages = [message.model_dump() for message in request.messages]
    if messages[-1]["role"] != "user":
        raise HTTPException(status_code=422, detail="The last message must come from the traveller.")
    return ai_chat.chat_turn(messages, request.choices, request.asked, request.days, regions())


@app.post("/plan")
def plan(request: PlanRequest):
    """Facts about one region in, a day-by-day route out."""
    return ai_chat.plan_region(request.facts, request.days, request.lang)
