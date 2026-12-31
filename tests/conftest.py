"""Shared offline pytest fixtures for all 3 subteams."""

from __future__ import annotations

import pytest

from evidenceshop.exchange import InMemoryExchange
from evidenceshop.seed_data import build_seed_environment


@pytest.fixture()
def exchange() -> InMemoryExchange:
    return InMemoryExchange()


@pytest.fixture()
def seeded_env():
    """Returns (artifact_store, catalog_dict, seeded_order_dict)."""
    return build_seed_environment()
