"""Unit tests for field validation, no HTTP involved."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas import VehicleCreate, VehicleOut, VehicleUpdate


def errors_for(payload: dict) -> set[str]:
    """Return the set of field names that failed validation."""
    with pytest.raises(ValidationError) as exc:
        VehicleCreate.model_validate(payload)
    return {str(e["loc"][0]) for e in exc.value.errors()}


def test_valid_payload_parses(vehicle_payload):
    v = VehicleCreate.model_validate(vehicle_payload)
    assert v.horse_power == 240
    assert v.purchase_price == Decimal("27500.5")


def test_vin_is_trimmed_and_uppercased(vehicle_payload):
    vehicle_payload["vin"] = "  1hgcm82633a004352 "
    v = VehicleCreate.model_validate(vehicle_payload)
    assert v.vin == "1HGCM82633A004352"


@pytest.mark.parametrize(
    "bad_vin", ["", "   ", "ABC-123", "A" * 18, 12345, None]
)
def test_bad_vins_rejected(vehicle_payload, bad_vin):
    vehicle_payload["vin"] = bad_vin
    assert "vin" in errors_for(vehicle_payload)


@pytest.mark.parametrize("bad", ["240", 240.5, True, 0, -5, None])
def test_horse_power_must_be_positive_int(vehicle_payload, bad):
    vehicle_payload["horse_power"] = bad
    assert "horse_power" in errors_for(vehicle_payload)


@pytest.mark.parametrize("bad", ["2023", 1800, True, None])
def test_bad_model_year(vehicle_payload, bad):
    vehicle_payload["model_year"] = bad
    assert "model_year" in errors_for(vehicle_payload)


def test_model_year_far_future_rejected(vehicle_payload):
    vehicle_payload["model_year"] = datetime.now(UTC).year + 5
    assert "model_year" in errors_for(vehicle_payload)


@pytest.mark.parametrize("bad", [-1, "100.00", True, None, Decimal("10.123")])
def test_bad_purchase_price(vehicle_payload, bad):
    vehicle_payload["purchase_price"] = bad
    assert "purchase_price" in errors_for(vehicle_payload)


@pytest.mark.parametrize(
    "field",
    ["manufacturer_name", "description", "model_name", "fuel_type"],
)
def test_blank_or_null_strings_rejected(vehicle_payload, field):
    vehicle_payload[field] = "   "
    assert field in errors_for(vehicle_payload)
    vehicle_payload[field] = None
    assert field in errors_for(vehicle_payload)


def test_missing_fields_all_reported():
    # Every required field should show up in one response
    assert errors_for({}) == {
        "vin",
        "manufacturer_name",
        "description",
        "horse_power",
        "model_name",
        "model_year",
        "purchase_price",
        "fuel_type",
    }


def test_unknown_field_rejected(vehicle_payload):
    vehicle_payload["colour"] = "red"
    assert "colour" in errors_for(vehicle_payload)


def test_update_vin_is_optional(vehicle_payload):
    del vehicle_payload["vin"]
    assert VehicleUpdate.model_validate(vehicle_payload).vin is None


def test_price_serializes_as_json_number():
    out = VehicleOut(
        id=1,
        vin="X1",
        manufacturer_name="m",
        description="d",
        horse_power=1,
        model_name="n",
        model_year=2020,
        purchase_price=Decimal("10.25"),
        fuel_type="f",
    )
    assert out.model_dump(mode="json")["purchase_price"] == 10.25
