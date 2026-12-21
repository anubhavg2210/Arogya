"""Authenticated healthcare plan routes (Backend Module 4)."""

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
    CreatePlanRequest,
    HealthcarePlan,
    PlanStatus,
    UpdatePlanRequest,
    UserProfile,
)
from app.services import family_service
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/plans", tags=["Healthcare Plans"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired Firebase/Google ID token."},
    503: {"model": ErrorResponse, "description": "Firebase/Google auth not configured or persistent repository required."},
}


@router.post(
    "",
    response_model=ApiResponse[HealthcarePlan],
    response_model_exclude_unset=True,
    status_code=201,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Create a healthcare plan for an owned family member",
)
def create_plan(
    payload: CreatePlanRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.create_plan(repo, user, payload), status_code=201
    )


@router.get(
    "",
    response_model=ApiResponse[list[HealthcarePlan]],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 422: {"model": ErrorResponse}},
    summary="List healthcare plans for authenticated user's family members",
)
def list_plans(
    member_id: str | None = Query(default=None, min_length=1, max_length=100),
    status: PlanStatus | None = Query(default=None),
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
        family_service.list_plans(
            repo,
            user,
            member_id=member_id,
            status=status,
            limit=effective_limit,
            offset=offset,
        )
    )


@router.get(
    "/{plan_instance_id}",
    response_model=ApiResponse[HealthcarePlan],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Get a single owned healthcare plan",
)
def get_plan(
    plan_instance_id: str,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(family_service.get_plan(repo, user, plan_instance_id))


@router.patch(
    "/{plan_instance_id}",
    response_model=ApiResponse[HealthcarePlan],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Update an owned healthcare plan",
)
def update_plan(
    plan_instance_id: str,
    payload: UpdatePlanRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.update_plan(repo, user, plan_instance_id, payload)
    )


@router.delete(
    "/{plan_instance_id}",
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Delete an owned healthcare plan",
)
def delete_plan(
    plan_instance_id: str,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.delete_plan(repo, user, plan_instance_id)
    )
