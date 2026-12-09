"""Request and response shapes plus all field validation."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    field_validator,
)
from pydantic.json_schema import JsonDict

# VIN is letters and digits only, up to 17 chars (the ISO length).
# It is trimmed and uppercased so storage is always canonical.
VinStr = Annotated[
    str,
    StringConstraints(
        strict=True,
        strip_whitespace=True,
        to_upper=True,
        min_length=1,
        max_length=17,
        # Pattern is checked before to_upper, so allow both cases
        pattern=r"^[A-Za-z0-9]+$",
    ),
]

# Money is exact. Sent back to clients as a JSON number.
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]

# Example body that prefills the "Try it out" box in /docs
EXAMPLE: JsonDict = {
    "vin": "1HGCM82633A004352",
    "manufacturer_name": "Honda",
    "description": "Silver sedan, one owner",
    "horse_power": 240,
    "model_name": "Accord",
    "model_year": 2023,
    "purchase_price": 27500.50,
    "fuel_type": "Gasoline",
}


class VehicleAttributes(BaseModel):
    """Every attribute except the VIN. All required, none null."""

    model_config = ConfigDict(
        extra="forbid",  # unknown keys are an error
        str_strip_whitespace=True,  # trim every string
        str_min_length=1,  # so "" and "   " are rejected
        json_schema_extra={"examples": [EXAMPLE]},
    )

    # strict=True means "240" or true is rejected, not converted
    manufacturer_name: str = Field(strict=True, max_length=100)
    description: str = Field(strict=True, max_length=1000)
    horse_power: int = Field(strict=True, gt=0, le=10_000)
    model_name: str = Field(strict=True, max_length=100)
    model_year: int = Field(strict=True, ge=1886)
    purchase_price: Price
    fuel_type: str = Field(strict=True, max_length=50)

    @field_validator("purchase_price", mode="before")
    @classmethod
    def price_must_be_number(cls, value: Any) -> Any:
        # bool is a subclass of int, so rule it out by hand.
        # Strings are refused so the API contract stays numeric.
        if isinstance(value, bool) or not isinstance(
            value, (int, float, Decimal)
        ):
            raise ValueError("purchase_price must be a number")
        return value

    @field_validator("model_year")
    @classmethod
    def year_not_far_future(cls, value: int) -> int:
        # Next year's models go on sale early, so allow +1
        latest = datetime.now(UTC).year + 1
        if value > latest:
            raise ValueError(f"model_year must be <= {latest}")
        return value


class VehicleCreate(VehicleAttributes):
    """POST body. The VIN is required."""

    vin: VinStr


class VehicleUpdate(VehicleAttributes):
    """PUT body. The VIN comes from the URL, so it is optional
    here, but if present it must match the URL (checked in the
    route)."""

    vin: VinStr | None = None


class VehicleOut(BaseModel):
    """Response body. Built straight from the database row."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    vin: str
    manufacturer_name: str
    description: str
    horse_power: int
    model_name: str
    model_year: int
    purchase_price: Price
    fuel_type: str
