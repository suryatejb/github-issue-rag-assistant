from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    mode: Literal["bm25", "semantic", "hybrid"] = Field(default="bm25")
    top_k: int = Field(default=5, ge=1, le=20)


class IssueCardResponse(BaseModel):
    issue_number: int
    title: str
    state: str
    url: str
    snippet: str
    matched_passage_id: str
    source_url: str
    score: float


class SearchResponse(BaseModel):
    results: list[IssueCardResponse]


class HealthResponse(BaseModel):
    status: str
    indexed_passages: int
    enabled_modes: list[str]
