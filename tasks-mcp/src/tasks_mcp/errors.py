"""Structured tool errors per §4a."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

ErrorCode = Literal[
    "not_found",
    "ambiguous_ref",
    "bad_time",
    "bad_input",
    "conflict",
]


class ToolError(Exception):
    """Raised by tools to surface a structured failure to the caller."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_model(self) -> "ToolErrorModel":
        return ToolErrorModel(
            code=self.code, message=self.message, details=self.details
        )


class ToolErrorModel(BaseModel):
    code: ErrorCode
    message: str
    details: dict[str, Any] = {}
