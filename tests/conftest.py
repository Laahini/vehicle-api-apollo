"""Shared pytest fixtures."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    # Fresh in memory database per test, so tests never
    # depend on each other or touch a real file
    app = create_app("sqlite://")
    with TestClient(app) as test_client:  # runs startup
        yield test_client


@pytest.fixture
def vehicle_payload() -> dict[str, Any]:
    # A known good body. Tests copy and tweak it.
    return {
        "vin": "1HGCM82633A004352",
        "manufacturer_name": "Honda",
        "description": "Silver sedan, one owner",
        "horse_power": 240,
        "model_name": "Accord",
        "model_year": 2023,
        "purchase_price": 27500.50,
        "fuel_type": "Gasoline",
    }
