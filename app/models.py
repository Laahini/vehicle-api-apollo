"""ORM model for the Vehicle table."""

from decimal import Decimal

from sqlalchemy import Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Vehicle(Base):
    __tablename__ = "vehicle"

    # Surrogate key assigned by the database on insert
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    # Natural key. NOCASE collation makes the UNIQUE index
    # case insensitive at the database level, so "abc" and
    # "ABC" can never both exist even under a race.
    vin: Mapped[str] = mapped_column(
        String(17, collation="NOCASE"),
        unique=True,
        nullable=False,
        index=True,
    )

    manufacturer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    horse_power: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_year: Mapped[int] = mapped_column(Integer, nullable=False)

    # Exact decimal storage, never a float
    purchase_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=False
    )
    fuel_type: Mapped[str] = mapped_column(String(50), nullable=False)
