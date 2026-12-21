"""Authenticated reminder routes (Backend Module 4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.exceptions import InvalidParametersError
from app.repositories.user_data_base import UserDataRepository
from app.repositories.user_data_provider import get_user_data_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.family_plans import (
    CreateReminderRequest,
    Reminder,
    UpdateReminderRequest,
    UserProfile,
)
from app.services import family_service
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/reminders", tags=["Reminders"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired Firebase/Google ID token."},
    503: {"model": ErrorResponse, "description": "Firebase/Google auth not configured or persistent repository required."},
}


@router.post(
    "",
    response_model=ApiResponse[Reminder],
    response_model_exclude_unset=True,
    status_code=201,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Create a reminder for an owned family member",
)
def create_reminder(
    payload: CreateReminderRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.create_reminder(repo, user, payload), status_code=201
    )


@router.get(
    "",
    response_model=ApiResponse[list[Reminder]],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 422: {"model": ErrorResponse}},
    summary="List reminders for authenticated user's family members",
)
def list_reminders(
    member_id: str | None = Query(default=None, min_length=1, max_length=100),
    upcoming_only: bool = Query(default=False),
    is_completed: bool | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    effective_limit = settings.default_page_limit if limit is None else limit
    if effective_limit > settings.max_page_limit:
        raise InvalidParametersError(
            code="pagination_limit_exceeded",
            message=f"'limit' cannot exceed MAX_PAGE_LIMIT ({settings.max_page_limit}).",
            details={"limit": effective_limit, "max_page_limit": settings.max_page_limit},
        )
    return envelope_json_response(
        family_service.list_reminders(
            repo,
            user,
            member_id=member_id,
            upcoming_only=upcoming_only,
            is_completed=is_completed,
            limit=effective_limit,
            offset=offset,
        )
    )


@router.patch(
    "/{reminder_id}",
    response_model=ApiResponse[Reminder],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Update title, due_datetime, or is_completed for an owned reminder",
)
def update_reminder(
    reminder_id: str,
    payload: UpdateReminderRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.update_reminder(repo, user, reminder_id, payload)
    )


@router.delete(
    "/{reminder_id}",
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Delete an owned reminder",
)
def delete_reminder(
    reminder_id: str,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.delete_reminder(repo, user, reminder_id)
    )
