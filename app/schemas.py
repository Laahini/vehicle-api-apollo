"""The rules every vehicle must follow (gate 2).

Pydantic models declare each field's type and limits. When a body
breaks a rule, Pydantic raises ValidationError, and errors.py turns
that into a 422 that lists every bad field at once.

Models in this file:
    VehicleAttributes  the 7 attributes and their rules (shared base)
    VehicleCreate      POST body, VIN required
    VehicleUpdate      PUT body, VIN optional
    VehicleOut         what every response looks like
"""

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

# ---------------------------------------------------------------------
# Reusable field types
# ---------------------------------------------------------------------

# A VIN: letters and digits only, 1 to 17 characters (17 is the real
# VIN length). Spaces are trimmed and letters uppercased, so "abc123 "
# is stored as "ABC123". That is what makes lookups case insensitive.
VinStr = Annotated[
    str,
    StringConstraints(
        strict=True,  # must be a string, not a number
        strip_whitespace=True,
        to_upper=True,
        min_length=1,
        max_length=17,
        # Checked before to_upper runs, so lowercase must be allowed.
        pattern=r"^[A-Za-z0-9]+$",
    ),
]

# A price: an exact Decimal, never negative, at most 12 digits with 2
# after the point (e.g. 9999999999.99). Sent back as a JSON number.
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]

# Sample body. Only used to prefill "Try it out" on the /docs page.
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


# ---------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------


class VehicleAttributes(BaseModel):
    """Every attribute except the VIN. All required, none can be null.

    POST and PUT both inherit from this, so the rules live in one place.
    """

    model_config = ConfigDict(
        extra="forbid",  # unknown keys (e.g. a typo) are an error
        str_strip_whitespace=True,  # trim spaces from every string
        str_min_length=1,  # after trimming, "" and "   " are rejected
        json_schema_extra={"examples": [EXAMPLE]},  # for /docs only
    )

    # strict=True turns off automatic conversion. Without it, "240"
    # would quietly become 240 and true would become 1.
    manufacturer_name: str = Field(strict=True, max_length=100)
    description: str = Field(strict=True, max_length=1000)
    horse_power: int = Field(strict=True, gt=0, le=10_000)
    model_name: str = Field(strict=True, max_length=100)
    model_year: int = Field(strict=True, ge=1886)  # first car: 1886
    purchase_price: Price
    fuel_type: str = Field(strict=True, max_length=50)

    @field_validator("purchase_price", mode="before")
    @classmethod
    def price_must_be_number(cls, value: Any) -> Any:
        """Accept only real numbers for the price.

        mode="before" runs this on the raw value, before Pydantic
        tries to convert it to a Decimal.
        """
        # In Python, True is a kind of int, so check bool first.
        # Strings like "100" are refused so the API stays numeric.
        if isinstance(value, bool) or not isinstance(
            value, (int, float, Decimal)
        ):
            raise ValueError("purchase_price must be a number")
        return value

    @field_validator("model_year")
    @classmethod
    def year_not_far_future(cls, value: int) -> int:
        """Allow model years up to next year.

        Next year's models go on sale early. The limit is computed from
        today's date, so it never needs updating.
        """
        latest = datetime.now(UTC).year + 1
        if value > latest:
            raise ValueError(f"model_year must be <= {latest}")
        return value


class VehicleCreate(VehicleAttributes):
    """POST /vehicle body. Every attribute plus a required VIN."""

    vin: VinStr


class VehicleUpdate(VehicleAttributes):
    """PUT /vehicle/{vin} body.

    The VIN is already in the URL, so it is optional here. If it is
    sent, the route checks that it matches the URL.
    """

    vin: VinStr | None = None


# ---------------------------------------------------------------------
# Response model
# ---------------------------------------------------------------------


class VehicleOut(BaseModel):
    """What every vehicle response looks like.

    No strict rules here: the data already passed validation on the
    way in, so this only shapes it for the client.
    """

    # Lets Pydantic read fields straight off a SQLAlchemy row object.
    model_config = ConfigDict(from_attributes=True)

    id: int  # the unique identifier the database assigned
    vin: str
    manufacturer_name: str
    description: str
    horse_power: int
    model_name: str
    model_year: int
    purchase_price: Price
    fuel_type: str
