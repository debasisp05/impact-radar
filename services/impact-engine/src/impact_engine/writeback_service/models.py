from pydantic import BaseModel


class WriteBackResult(BaseModel):
    """Mirrors WriteBackResult in contracts/impact-api.yaml."""

    success: bool
    urn: str
    applied_as: str
    summary: str
    error: str | None = None
