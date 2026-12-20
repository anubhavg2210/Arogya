"""Schemas for Backend Module 4: identity, family profiles, plans, and reminders."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import ProvenanceMixin

LanguageCode = Literal["en", "hi"]
FamilyRelation = Literal["Self", "Father", "Mother", "Spouse", "Child", "Other"]
BloodGroup = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
PlanStatus = Literal["planned", "active", "completed", "cancelled"]
ReminderType = Literal["appointment", "test", "medication", "followup", "other"]

_FULL_ABHA_DIGITS_RE = re.compile(r"^\d{14}$")
_MASKED_ABHA_RE = re.compile(r"^[Xx*0-9\- ]{6,32}$")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_\-:.]{1,100}$")


def _validate_masked_abha(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    digits_only = re.sub(r"[\-\s]", "", cleaned)
    if _FULL_ABHA_DIGITS_RE.fullmatch(digits_only):
        raise ValueError(
            "Full 14-digit ABHA numbers must not be stored; provide a masked value "
            "(e.g., 'XX-XXXX-XXXX-1234')."
        )
    if not ("*" in cleaned or "x" in cleaned.lower()) or not _MASKED_ABHA_RE.fullmatch(
        cleaned
    ):
        raise ValueError(
            "abha_number_masked must be masked using 'X' or '*' characters "
            "(e.g., 'XX-XXXX-XXXX-1234')."
        )
    return cleaned


def _validate_timezone_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            "due_datetime must be timezone-aware (include 'Z' or UTC offset, e.g., '+05:30')."
        )
    return value


def _validate_safe_id(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not _SAFE_ID_RE.fullmatch(cleaned):
        raise ValueError("Invalid identifier format.")
    return cleaned


def validate_budget_order(
    budget_min: float | None,
    budget_expected: float | None,
    budget_max: float | None,
) -> None:
    """Validate non-negativity and min <= expected <= max for budget amounts."""
    for label, amount in (
        ("budget_min_inr", budget_min),
        ("budget_expected_inr", budget_expected),
        ("budget_max_inr", budget_max),
    ):
        if amount is not None and amount < 0:
            raise ValueError(f"{label} must be non-negative.")

    if budget_min is not None and budget_expected is not None and budget_min > budget_expected:
        raise ValueError("budget_min_inr must be <= budget_expected_inr.")
    if (
        budget_expected is not None
        and budget_max is not None
        and budget_expected > budget_max
    ):
        raise ValueError("budget_expected_inr must be <= budget_max_inr.")
    if budget_min is not None and budget_max is not None and budget_min > budget_max:
        raise ValueError("budget_min_inr must be <= budget_max_inr.")


# ---------------------------------------------------------------------------
# User identity & preferences
# ---------------------------------------------------------------------------


class UserProfile(BaseModel):
    """Authenticated user profile derived from verified Google ID token."""

    user_id: str
    google_sub: str
    name: str | None = None
    email: str | None = None
    avatar_url: str | None = None
    preferred_lang: LanguageCode = "en"
    privacy_consent_accepted: bool = False
    consent_timestamp: datetime | None = None
    created_at: datetime


class UpdateUserPreferencesRequest(BaseModel):
    """Allowed preference updates for PATCH /api/family/me/preferences."""

    model_config = ConfigDict(extra="forbid")

    preferred_lang: LanguageCode | None = None
    privacy_consent_accepted: bool | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> UpdateUserPreferencesRequest:
        if self.preferred_lang is None and self.privacy_consent_accepted is None:
            raise ValueError(
                "At least one of 'preferred_lang' or 'privacy_consent_accepted' must be provided."
            )
        return self


# ---------------------------------------------------------------------------
# Family members
# ---------------------------------------------------------------------------


class FamilyMember(BaseModel):
    """Family member record owned by an authenticated user."""

    member_id: str
    user_id: str
    name: str
    relation: FamilyRelation
    age: int | None = None
    blood_group: BloodGroup | None = None
    known_conditions: str | None = None
    abha_number_masked: str | None = None
    abha_address: str | None = None
    abha_consent_enabled: bool = False


class CreateFamilyMemberRequest(BaseModel):
    """Create payload for POST /api/family/members."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    relation: FamilyRelation
    age: int | None = Field(default=None, ge=0, le=130)
    blood_group: BloodGroup | None = None
    known_conditions: str | None = Field(default=None, max_length=500)
    abha_number_masked: str | None = Field(default=None, max_length=32)
    abha_address: str | None = Field(default=None, max_length=100)
    abha_consent_enabled: bool = False

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be empty.")
        return cleaned

    @field_validator("known_conditions", "abha_address")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("abha_number_masked")
    @classmethod
    def check_masked_abha(cls, value: str | None) -> str | None:
        return _validate_masked_abha(value)


class UpdateFamilyMemberRequest(BaseModel):
    """Allowed update fields for PATCH /api/family/members/{member_id}."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    relation: FamilyRelation | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    blood_group: BloodGroup | None = None
    known_conditions: str | None = Field(default=None, max_length=500)
    abha_number_masked: str | None = Field(default=None, max_length=32)
    abha_address: str | None = Field(default=None, max_length=100)
    abha_consent_enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be empty.")
        return cleaned

    @field_validator("known_conditions", "abha_address")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("abha_number_masked")
    @classmethod
    def check_masked_abha(cls, value: str | None) -> str | None:
        return _validate_masked_abha(value)


class DeleteMemberData(BaseModel):
    """Response payload for DELETE /api/family/members/{member_id}."""

    deleted: bool = True
    member_id: str


# ---------------------------------------------------------------------------
# Healthcare plans
# ---------------------------------------------------------------------------


class HealthcarePlan(ProvenanceMixin):
    """Healthcare plan linked to a user-owned family member."""

    plan_instance_id: str
    member_id: str
    hospital_id: str | None = None
    doctor_id: str | None = None
    treatment_name: str
    room_category: str | None = None
    status: PlanStatus = "planned"
    registered_date: date
    budget_min_inr: float | None = None
    budget_expected_inr: float | None = None
    budget_max_inr: float | None = None
    estimated_savings_inr: float | None = None
    itemized_breakdown_json: dict[str, Any] | None = None


class CreatePlanRequest(BaseModel):
    """Create payload for POST /api/plans."""

    model_config = ConfigDict(extra="forbid")

    member_id: str = Field(..., min_length=1, max_length=100)
    hospital_id: str | None = Field(default=None, max_length=100)
    doctor_id: str | None = Field(default=None, max_length=100)
    treatment_name: str = Field(..., min_length=1, max_length=150)
    room_category: str | None = Field(default=None, max_length=50)
    status: PlanStatus = "planned"
    registered_date: date | None = None
    budget_min_inr: float | None = Field(default=None, ge=0)
    budget_expected_inr: float | None = Field(default=None, ge=0)
    budget_max_inr: float | None = Field(default=None, ge=0)
    estimated_savings_inr: float | None = Field(default=None, ge=0)
    itemized_breakdown_json: dict[str, Any] | None = None

    @field_validator("member_id", "hospital_id", "doctor_id")
    @classmethod
    def check_ids(cls, value: str | None) -> str | None:
        return _validate_safe_id(value)

    @field_validator("treatment_name")
    @classmethod
    def strip_treatment_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("treatment_name must not be empty.")
        return cleaned

    @field_validator("room_category")
    @classmethod
    def strip_room_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def check_budget_range(self) -> CreatePlanRequest:
        validate_budget_order(
            self.budget_min_inr, self.budget_expected_inr, self.budget_max_inr
        )
        return self


class UpdatePlanRequest(BaseModel):
    """Allowed update fields for PATCH /api/plans/{plan_instance_id}."""

    model_config = ConfigDict(extra="forbid")

    hospital_id: str | None = Field(default=None, max_length=100)
    doctor_id: str | None = Field(default=None, max_length=100)
    treatment_name: str | None = Field(default=None, min_length=1, max_length=150)
    room_category: str | None = Field(default=None, max_length=50)
    status: PlanStatus | None = None
    registered_date: date | None = None
    budget_min_inr: float | None = Field(default=None, ge=0)
    budget_expected_inr: float | None = Field(default=None, ge=0)
    budget_max_inr: float | None = Field(default=None, ge=0)
    estimated_savings_inr: float | None = Field(default=None, ge=0)
    itemized_breakdown_json: dict[str, Any] | None = None

    @field_validator("hospital_id", "doctor_id")
    @classmethod
    def check_ids(cls, value: str | None) -> str | None:
        return _validate_safe_id(value)

    @field_validator("treatment_name")
    @classmethod
    def strip_treatment_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("treatment_name must not be empty.")
        return cleaned

    @field_validator("room_category")
    @classmethod
    def strip_room_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------


class Reminder(BaseModel):
    """Reminder linked to a user-owned family member (and optionally a plan)."""

    reminder_id: str
    member_id: str
    plan_instance_id: str | None = None
    title: str
    reminder_type: ReminderType
    due_datetime: datetime
    is_completed: bool = False
    created_at: datetime


class CreateReminderRequest(BaseModel):
    """Create payload for POST /api/reminders."""

    model_config = ConfigDict(extra="forbid")

    member_id: str = Field(..., min_length=1, max_length=100)
    plan_instance_id: str | None = Field(default=None, max_length=100)
    title: str = Field(..., min_length=1, max_length=200)
    reminder_type: ReminderType
    due_datetime: datetime

    @field_validator("member_id", "plan_instance_id")
    @classmethod
    def check_ids(cls, value: str | None) -> str | None:
        return _validate_safe_id(value)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be empty.")
        return cleaned

    @field_validator("due_datetime")
    @classmethod
    def check_tz_aware(cls, value: datetime) -> datetime:
        return _validate_timezone_aware(value)


class UpdateReminderRequest(BaseModel):
    """Strict allowlist for PATCH /api/reminders/{reminder_id}."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_datetime: datetime | None = None
    is_completed: bool | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title must not be empty.")
        return cleaned

    @field_validator("due_datetime")
    @classmethod
    def check_tz_aware(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _validate_timezone_aware(value)
