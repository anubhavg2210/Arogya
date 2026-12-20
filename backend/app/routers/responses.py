"""Shared response serialization helper for consistent envelopes."""

from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse

from app.schemas.common import ApiResponse


def envelope_json_response(envelope: ApiResponse[Any], status_code: int = 200) -> JSONResponse:
    """Serialize an ApiResponse while omitting unset optional fields like distance_km.

    Explicitly passed ``None`` fields (e.g. ``error: null``, ``last_verified: null``,
    ``lab_price_inr: null``, ``savings_inr: null``) are always preserved as JSON null.
    """
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json", exclude_unset=True),
    )
