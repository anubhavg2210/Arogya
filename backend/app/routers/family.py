"""Authenticated user profile and family member routes (Backend Module 4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.repositories.user_data_base import UserDataRepository
from app.repositories.user_data_provider import get_user_data_repository
from app.routers.responses import envelope_json_response
from app.schemas.common import ApiResponse, ErrorResponse
from app.schemas.family_plans import (
    CreateFamilyMemberRequest,
    DeleteMemberData,
    FamilyMember,
    UpdateFamilyMemberRequest,
    UpdateUserPreferencesRequest,
    UserProfile,
)
from app.services import family_service
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/family", tags=["Family Profiles & Identity"])

_AUTH_RESPONSES = {
    401: {"model": ErrorResponse, "description": "Missing, invalid, or expired Firebase/Google ID token."},
    503: {"model": ErrorResponse, "description": "Firebase/Google auth not configured or persistent repository required."},
}


@router.get(
    "/me",
    response_model=ApiResponse[UserProfile],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES},
    summary="Get authenticated user profile",
    description="Returns the profile for the user identified by the verified Firebase or Google ID token.",
)
def get_me(
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(family_service.get_me(user, repo=repo))


@router.patch(
    "/me/preferences",
    response_model=ApiResponse[UserProfile],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 422: {"model": ErrorResponse}},
    summary="Update language and privacy consent preferences",
    description=(
        "Updates preferred_lang and/or privacy_consent_accepted. Sets "
        "consent_timestamp only when privacy_consent_accepted becomes true."
    ),
)
def update_preferences(
    payload: UpdateUserPreferencesRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(family_service.update_preferences(repo, user, payload))


@router.post(
    "/members",
    response_model=ApiResponse[FamilyMember],
    response_model_exclude_unset=True,
    status_code=201,
    responses={**_AUTH_RESPONSES, 422: {"model": ErrorResponse}},
    summary="Create a family member profile",
    description=(
        "Creates a family member owned by the authenticated user. Full 14-digit "
        "ABHA numbers are rejected; only masked ABHA numbers are allowed."
    ),
)
def create_member(
    payload: CreateFamilyMemberRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.create_member(repo, user, payload), status_code=201
    )


@router.get(
    "/members",
    response_model=ApiResponse[list[FamilyMember]],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES},
    summary="List authenticated user's family members",
)
def list_members(
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(family_service.list_members(repo, user))


@router.get(
    "/members/{member_id}",
    response_model=ApiResponse[FamilyMember],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}},
    summary="Get a single owned family member",
)
def get_member(
    member_id: str,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(family_service.get_member(repo, user, member_id))


@router.patch(
    "/members/{member_id}",
    response_model=ApiResponse[FamilyMember],
    response_model_exclude_unset=True,
    responses={**_AUTH_RESPONSES, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Update an owned family member",
)
def update_member(
    member_id: str,
    payload: UpdateFamilyMemberRequest,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(
        family_service.update_member(repo, user, member_id, payload)
    )


@router.delete(
    "/members/{member_id}",
    response_model=ApiResponse[DeleteMemberData],
    response_model_exclude_unset=True,
    responses={
        **_AUTH_RESPONSES,
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Related plans or reminders exist."},
    },
    summary="Delete an owned family member",
)
def delete_member(
    member_id: str,
    user: UserProfile = Depends(get_current_user),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> JSONResponse:
    return envelope_json_response(family_service.delete_member(repo, user, member_id))
