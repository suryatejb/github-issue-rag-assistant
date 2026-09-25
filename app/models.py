from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Issue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    repository: str
    number: int
    title: str
    body: str
    state: str
    labels: list[str] = Field(default_factory=list)
    html_url: str
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None = None


class Comment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    issue_number: int
    body: str
    html_url: str
    created_at: datetime
    author_association: str | None = None


class Passage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    passage_id: str
    issue_number: int
    kind: Literal["issue_body", "comment"]
    source_url: str
    text: str
    position: int
