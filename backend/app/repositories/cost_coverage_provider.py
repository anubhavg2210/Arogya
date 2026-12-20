"""FastAPI dependency provider for the active CostCoverageRepository adapter.

To plug in a real database or CSV/JSON loader later, register it in
``get_cost_coverage_repository`` based on ``Settings.repository_backend`` (or
override the dependency in tests).
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings, get_settings
from app.repositories.cost_coverage_base import CostCoverageRepository
from app.repositories.cost_coverage_demo_repository import DemoCostCoverageRepository
from app.repositories.data_repositories import DataCostCoverageRepository


@lru_cache(maxsize=1)
def _build_default_cost_coverage_repository(
    backend_name: str,
) -> CostCoverageRepository:
    if backend_name == "demo":
        return DemoCostCoverageRepository()
    if backend_name == "data":
        return DataCostCoverageRepository()
    raise ValueError(
        f"Unsupported REPOSITORY_BACKEND '{backend_name}'. "
        "Supported values: 'demo', 'data'."
    )


def get_cost_coverage_repository(
    settings: Settings = Depends(get_settings),
) -> CostCoverageRepository:
    """Return the configured CostCoverageRepository adapter."""
    return _build_default_cost_coverage_repository(settings.repository_backend)
