"""Pydantic request/response schemas for the FastAPI REST/WS server (M13)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RunStartRequest(BaseModel):
    mode: Literal["real", "hil", "virtual", "replay"] = "virtual"
    run_id: str | None = None
    seed: int = 42
    gnss_denied: bool = False
    time_compression: float = Field(default=1.0, ge=1.0)


class AckRequest(BaseModel):
    beacon_id: int = 1
    seq: int = 0
    code: int = Field(default=1, ge=1, le=3)
