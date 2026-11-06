from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()


class ScrapeRequest(BaseModel):
    request_id: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/executions")
def create_execution(request: ScrapeRequest):
    return {
        "request_id": request.request_id,
        "status": "received",
    }