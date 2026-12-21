"""Service logic for Module 4: family profiles, healthcare plans, and reminders."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.exceptions import ConflictError, InvalidParametersError, NotFoundError
from app.repositories.user_data_base import UserDataRepository
from app.schemas.common import ApiResponse, ResponseMeta
from app.schemas.family_plans import (
    CreateFamilyMemberRequest,
    CreatePlanRequest,
    CreateReminderRequest,
    DeleteMemberData,
    FamilyMember,
    HealthcarePlan,
    PlanStatus,
    Reminder,
    UpdateFamilyMemberRequest,
    UpdatePlanRequest,
    UpdateReminderRequest,
    UpdateUserPreferencesRequest,
    UserProfile,
    validate_budget_order,
)

DEMO_STORE_NOTE = (
    "Module 4 is currently backed by a local DEMO-ONLY in-memory repository "
    "(not persistent, not multi-worker safe, blocked when APP_ENV=production)."
)

POSTGRES_STORE_NOTE = (
    "Module 4 user profiles, family members, plans, and reminders are persisted in PostgreSQL "
    "with owner-scoped queries (user_id isolation)."
)

ABHA_CONSENT_NOTE = (
    "abha_number_masked and abha_consent_enabled are stored preferences only; "
    "no live ABDM/ABHA linking or health-record fetching is performed."
)


def _enforce_abha_consent(
    *,
    abha_consent_enabled: bool,
    abha_number_masked: str | None,
    abha_address: str | None,
) -> None:
    if not abha_consent_enabled and (abha_number_masked or abha_address):
        raise InvalidParametersError(
            code="abha_consent_required",
            message=(
                "Enable abha_consent_enabled=true before storing abha_number_masked "
                "or abha_address."
            ),
            details={"field": "abha_consent_enabled"},
        )


def _user_meta(
    *,
    repo: UserDataRepository | None = None,
    count: int | None = None,
    total: int | None = None,
    limit: int | None = None,
    offset: int | None = None,
    extra_notes: list[str] | None = None,
) -> ResponseMeta:
    is_persistent = bool(getattr(repo, "is_persistent", False))
    notes = [POSTGRES_STORE_NOTE if is_persistent else DEMO_STORE_NOTE]
    if extra_notes:
        notes.extend(extra_notes)
    kwargs: dict[str, Any] = {
        "source": "provider_supplied" if is_persistent else "synthetic_demo",
        "data_status": "unverified" if is_persistent else "synthetic",
        "last_verified": None,
        "notes": notes,
    }
    if count is not None:
        kwargs["count"] = count
    if total is not None:
        kwargs["total"] = total
    if limit is not None:
        kwargs["limit"] = limit
    if offset is not None:
        kwargs["offset"] = offset
    return ResponseMeta(**kwargs)


# ---------------------------------------------------------------------------
# User profile & preferences
# ---------------------------------------------------------------------------


def get_me(user: UserProfile, repo: UserDataRepository | None = None) -> ApiResponse[UserProfile]:
    return ApiResponse(data=user, meta=_user_meta(repo=repo), error=None)


def update_preferences(
    repo: UserDataRepository,
    user: UserProfile,
    payload: UpdateUserPreferencesRequest,
) -> ApiResponse[UserProfile]:
    updates: dict[str, Any] = {}
    if payload.preferred_lang is not None:
        updates["preferred_lang"] = payload.preferred_lang

    if payload.privacy_consent_accepted is not None:
        updates["privacy_consent_accepted"] = payload.privacy_consent_accepted
        if payload.privacy_consent_accepted:
            if not user.privacy_consent_accepted or user.consent_timestamp is None:
                updates["consent_timestamp"] = datetime.now(timezone.utc)
        else:
            updates["consent_timestamp"] = None

    updated = repo.update_user_preferences(user.user_id, updates)
    if updated is None:
        raise NotFoundError(
            code="user_not_found",
            message="Authenticated user record was not found.",
            details={},
        )
    return ApiResponse(data=updated, meta=_user_meta(repo=repo), error=None)


# ---------------------------------------------------------------------------
# Family members
# ---------------------------------------------------------------------------


def create_member(
    repo: UserDataRepository,
    user: UserProfile,
    payload: CreateFamilyMemberRequest,
) -> ApiResponse[FamilyMember]:
    _enforce_abha_consent(
        abha_consent_enabled=payload.abha_consent_enabled,
        abha_number_masked=payload.abha_number_masked,
        abha_address=payload.abha_address,
    )
    member = repo.create_member(user.user_id, payload.model_dump())
    return ApiResponse(
        data=member,
        meta=_user_meta(repo=repo, extra_notes=[ABHA_CONSENT_NOTE]),
        error=None,
    )


def list_members(
    repo: UserDataRepository,
    user: UserProfile,
) -> ApiResponse[list[FamilyMember]]:
    members = repo.list_members(user.user_id)
    return ApiResponse(
        data=members,
        meta=_user_meta(repo=repo, count=len(members), total=len(members), extra_notes=[ABHA_CONSENT_NOTE]),
        error=None,
    )


def get_member(
    repo: UserDataRepository,
    user: UserProfile,
    member_id: str,
) -> ApiResponse[FamilyMember]:
    member = repo.get_member(user.user_id, member_id)
    if member is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    return ApiResponse(
        data=member,
        meta=_user_meta(repo=repo, extra_notes=[ABHA_CONSENT_NOTE]),
        error=None,
    )


def update_member(
    repo: UserDataRepository,
    user: UserProfile,
    member_id: str,
    payload: UpdateFamilyMemberRequest,
) -> ApiResponse[FamilyMember]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise InvalidParametersError(
            code="validation_error",
            message="Provide at least one allowed field to update.",
            details={},
        )
    if "name" in updates and updates["name"] is None:
        raise InvalidParametersError(
            code="validation_error",
            message="'name' cannot be null.",
            details={"field": "name"},
        )
    if "relation" in updates and updates["relation"] is None:
        raise InvalidParametersError(
            code="validation_error",
            message="'relation' cannot be null.",
            details={"field": "relation"},
        )
    if "abha_consent_enabled" in updates and updates["abha_consent_enabled"] is None:
        raise InvalidParametersError(
            code="validation_error",
            message="'abha_consent_enabled' cannot be null.",
            details={"field": "abha_consent_enabled"},
        )

    existing = repo.get_member(user.user_id, member_id)
    if existing is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    merged_consent = updates.get("abha_consent_enabled", existing.abha_consent_enabled)
    merged_abha_num = updates.get("abha_number_masked", existing.abha_number_masked)
    merged_abha_addr = updates.get("abha_address", existing.abha_address)
    if "abha_number_masked" in updates or "abha_address" in updates:
        _enforce_abha_consent(
            abha_consent_enabled=bool(merged_consent),
            abha_number_masked=merged_abha_num,
            abha_address=merged_abha_addr,
        )

    member = repo.update_member(user.user_id, member_id, updates)
    if member is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    return ApiResponse(
        data=member,
        meta=_user_meta(repo=repo, extra_notes=[ABHA_CONSENT_NOTE]),
        error=None,
    )


def delete_member(
    repo: UserDataRepository,
    user: UserProfile,
    member_id: str,
) -> ApiResponse[DeleteMemberData]:
    existing = repo.get_member(user.user_id, member_id)
    if existing is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )

    plan_count, reminder_count = repo.count_related_records(user.user_id, member_id)
    if plan_count > 0 or reminder_count > 0:
        raise ConflictError(
            code="member_has_related_records",
            message=(
                "Cannot delete family member while related healthcare plans or "
                "reminders exist."
            ),
            details={"plan_count": plan_count, "reminder_count": reminder_count},
        )

    deleted = repo.delete_member(user.user_id, member_id)
    if not deleted:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    return ApiResponse(
        data=DeleteMemberData(deleted=True, member_id=member_id),
        meta=_user_meta(repo=repo),
        error=None,
    )


# ---------------------------------------------------------------------------
# Healthcare plans
# ---------------------------------------------------------------------------


def create_plan(
    repo: UserDataRepository,
    user: UserProfile,
    payload: CreatePlanRequest,
) -> ApiResponse[HealthcarePlan]:
    member = repo.get_member(user.user_id, payload.member_id)
    if member is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )

    data = payload.model_dump(exclude={"member_id"})
    if data["registered_date"] is None:
        data["registered_date"] = datetime.now(timezone.utc).date()

    plan = repo.create_plan(user.user_id, payload.member_id, data)
    if plan is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    return ApiResponse(data=plan, meta=_user_meta(repo=repo), error=None)


def list_plans(
    repo: UserDataRepository,
    user: UserProfile,
    *,
    member_id: str | None = None,
    status: PlanStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[HealthcarePlan]]:
    if member_id is not None and repo.get_member(user.user_id, member_id) is None:
        # Return empty list rather than leaking whether another user owns member_id
        return ApiResponse(
            data=[],
            meta=_user_meta(count=0, total=0, limit=limit, offset=offset),
            error=None,
        )

    all_plans = repo.list_plans(user.user_id, member_id=member_id, status=status)
    total = len(all_plans)
    page = all_plans[offset : offset + limit]
    return ApiResponse(
        data=page,
        meta=_user_meta(repo=repo, count=len(page), total=total, limit=limit, offset=offset),
        error=None,
    )


def get_plan(
    repo: UserDataRepository,
    user: UserProfile,
    plan_instance_id: str,
) -> ApiResponse[HealthcarePlan]:
    plan = repo.get_plan(user.user_id, plan_instance_id)
    if plan is None:
        raise NotFoundError(
            code="plan_not_found",
            message="Healthcare plan was not found.",
            details={},
        )
    return ApiResponse(data=plan, meta=_user_meta(repo=repo), error=None)


def update_plan(
    repo: UserDataRepository,
    user: UserProfile,
    plan_instance_id: str,
    payload: UpdatePlanRequest,
) -> ApiResponse[HealthcarePlan]:
    existing = repo.get_plan(user.user_id, plan_instance_id)
    if existing is None:
        raise NotFoundError(
            code="plan_not_found",
            message="Healthcare plan was not found.",
            details={},
        )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise InvalidParametersError(
            code="validation_error",
            message="Provide at least one allowed field to update.",
            details={},
        )

    for non_null_field in ("treatment_name", "status", "registered_date"):
        if non_null_field in updates and updates[non_null_field] is None:
            raise InvalidParametersError(
                code="validation_error",
                message=f"'{non_null_field}' cannot be null.",
                details={"field": non_null_field},
            )

    merged_min = updates.get("budget_min_inr", existing.budget_min_inr)
    merged_expected = updates.get("budget_expected_inr", existing.budget_expected_inr)
    merged_max = updates.get("budget_max_inr", existing.budget_max_inr)
    try:
        validate_budget_order(merged_min, merged_expected, merged_max)
    except ValueError as exc:
        raise InvalidParametersError(
            code="validation_error",
            message=str(exc),
            details={"fields": ["budget_min_inr", "budget_expected_inr", "budget_max_inr"]},
        ) from exc

    updated = repo.update_plan(user.user_id, plan_instance_id, updates)
    if updated is None:
        raise NotFoundError(
            code="plan_not_found",
            message="Healthcare plan was not found.",
            details={},
        )
    return ApiResponse(data=updated, meta=_user_meta(repo=repo), error=None)


def delete_plan(
    repo: UserDataRepository,
    user: UserProfile,
    plan_instance_id: str,
) -> ApiResponse[dict[str, Any]]:
    deleted = repo.delete_plan(user.user_id, plan_instance_id)
    if not deleted:
        raise NotFoundError(
            code="plan_not_found",
            message="Healthcare plan was not found.",
            details={},
        )
    return ApiResponse(
        data={"deleted": True, "plan_instance_id": plan_instance_id},
        meta=_user_meta(repo=repo),
        error=None,
    )


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------


def create_reminder(
    repo: UserDataRepository,
    user: UserProfile,
    payload: CreateReminderRequest,
) -> ApiResponse[Reminder]:
    member = repo.get_member(user.user_id, payload.member_id)
    if member is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )

    if payload.plan_instance_id is not None:
        plan = repo.get_plan(user.user_id, payload.plan_instance_id)
        if plan is None or plan.member_id != payload.member_id:
            raise NotFoundError(
                code="plan_not_found",
                message="Healthcare plan was not found for this family member.",
                details={},
            )

    data = payload.model_dump(exclude={"member_id"})
    reminder = repo.create_reminder(user.user_id, payload.member_id, data)
    if reminder is None:
        raise NotFoundError(
            code="member_not_found",
            message="Family member was not found.",
            details={},
        )
    return ApiResponse(data=reminder, meta=_user_meta(repo=repo), error=None)


def list_reminders(
    repo: UserDataRepository,
    user: UserProfile,
    *,
    member_id: str | None = None,
    upcoming_only: bool = False,
    is_completed: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> ApiResponse[list[Reminder]]:
    if member_id is not None and repo.get_member(user.user_id, member_id) is None:
        return ApiResponse(
            data=[],
            meta=_user_meta(count=0, total=0, limit=limit, offset=offset),
            error=None,
        )

    all_reminders = repo.list_reminders(
        user_id=user.user_id,
        member_id=member_id,
        upcoming_only=upcoming_only,
        is_completed=is_completed,
    )
    total = len(all_reminders)
    page = all_reminders[offset : offset + limit]
    return ApiResponse(
        data=page,
        meta=_user_meta(repo=repo, count=len(page), total=total, limit=limit, offset=offset),
        error=None,
    )


def update_reminder(
    repo: UserDataRepository,
    user: UserProfile,
    reminder_id: str,
    payload: UpdateReminderRequest,
) -> ApiResponse[Reminder]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise InvalidParametersError(
            code="validation_error",
            message="Provide at least one allowed field to update.",
            details={},
        )
    for non_null_field in ("title", "due_datetime", "is_completed"):
        if non_null_field in updates and updates[non_null_field] is None:
            raise InvalidParametersError(
                code="validation_error",
                message=f"'{non_null_field}' cannot be null.",
                details={"field": non_null_field},
            )

    updated = repo.update_reminder(user.user_id, reminder_id, updates)
    if updated is None:
        raise NotFoundError(
            code="reminder_not_found",
            message="Reminder was not found.",
            details={},
        )
    return ApiResponse(data=updated, meta=_user_meta(repo=repo), error=None)


def delete_reminder(
    repo: UserDataRepository,
    user: UserProfile,
    reminder_id: str,
) -> ApiResponse[dict[str, Any]]:
    deleted = repo.delete_reminder(user.user_id, reminder_id)
    if not deleted:
        raise NotFoundError(
            code="reminder_not_found",
            message="Reminder was not found.",
            details={},
        )
    return ApiResponse(
        data={"deleted": True, "reminder_id": reminder_id},
        meta=_user_meta(repo=repo),
        error=None,
    )
