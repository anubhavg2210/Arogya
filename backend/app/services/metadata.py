"""Helpers for conservative provenance metadata aggregation."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from app.schemas.common import (
    ABDM_STATUS_NOTE,
    DISTANCE_METHOD_NOTE,
    DataSource,
    DataStatus,
    ProvenanceMixin,
    ResponseMeta,
)

_SOURCE_TRUST_ORDER: dict[DataSource, int] = {
    "synthetic_demo": 0,
    "curated_public": 1,
    "provider_supplied": 2,
}

_STATUS_TRUST_ORDER: dict[DataStatus, int] = {
    "synthetic": 0,
    "unverified": 1,
    "verified": 2,
}


def build_response_meta(
    records: Sequence[ProvenanceMixin],
    *,
    count: int | None = None,
    total: int | None = None,
    limit: int | None = None,
    offset: int | None = None,
    include_distance_note: bool = False,
    include_abdm_note: bool = False,
    extra_notes: Sequence[str] = (),
) -> ResponseMeta:
    """Aggregate source, data_status, and last_verified conservatively.

    When mixing records, reports the lowest-trust ``source`` and ``data_status``
    so synthetic or unverified data is never misrepresented as verified.
    """
    if records:
        source: DataSource = min(
            (r.source for r in records),
            key=lambda s: _SOURCE_TRUST_ORDER[s],
        )
        data_status: DataStatus = min(
            (r.data_status for r in records),
            key=lambda s: _STATUS_TRUST_ORDER[s],
        )
        if data_status == "verified" and all(r.last_verified is not None for r in records):
            last_verified: date | None = min(
                r.last_verified for r in records if r.last_verified is not None
            )
        else:
            last_verified = None
    else:
        source = "synthetic_demo"
        data_status = "synthetic"
        last_verified = None

    notes: list[str] = []
    if data_status == "synthetic":
        notes.append(
            "Contains synthetic demo data for development only; ratings, fees, "
            "doctor schedules, and availability are not real or live."
        )
    elif data_status == "unverified":
        notes.append(
            "Contains unverified records; confirm prices, schedules, and availability "
            "directly with the facility."
        )
    if include_abdm_note:
        notes.append(ABDM_STATUS_NOTE)
    notes.extend(extra_notes)

    kwargs: dict[str, object] = {
        "source": source,
        "data_status": data_status,
        "last_verified": last_verified,
    }
    if count is not None:
        kwargs["count"] = count
    if total is not None:
        kwargs["total"] = total
    if limit is not None:
        kwargs["limit"] = limit
    if offset is not None:
        kwargs["offset"] = offset
    if include_distance_note:
        kwargs["distance_method"] = DISTANCE_METHOD_NOTE
    if notes:
        kwargs["notes"] = notes

    return ResponseMeta(**kwargs)
