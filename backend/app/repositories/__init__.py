"""Repository interfaces and adapters for Module 1."""

from app.repositories.base import FacilityRepository
from app.repositories.demo_repository import DemoFacilityRepository
from app.repositories.provider import get_facility_repository

__all__ = [
    "DemoFacilityRepository",
    "FacilityRepository",
    "get_facility_repository",
]
