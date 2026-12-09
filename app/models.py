"""The vehicle table.

SQLAlchemy reads this class and creates the matching table on startup
(see init_db in database.py). Each attribute below is one column.
"""

from decimal import Decimal

from sqlalchemy import Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Vehicle(Base):
    """One row in the vehicle table."""

    __tablename__ = "vehicle"

    # Mapped[...] is the Python type. mapped_column(...) is how the
    # column is stored. nullable=False makes the database itself refuse
    # empty values, as a backup to the API's own checks.

    # Surrogate key: a number the database assigns on insert. This is
    # the "unique identifier" returned when a vehicle is created.
    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    # Natural key: the real world VIN, used in every URL.
    # collation="NOCASE" makes SQLite compare it ignoring case, and
    # unique=True forbids duplicates. Together the database refuses
    # "abc123" when "ABC123" exists, even if two requests race.
    vin: Mapped[str] = mapped_column(
        String(17, collation="NOCASE"),
        unique=True,
        nullable=False,
        index=True,  # fast lookups by VIN
    )

    manufacturer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    horse_power: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_year: Mapped[int] = mapped_column(Integer, nullable=False)

    # Exact decimal: up to 12 digits, 2 after the point. A float column
    # would store 0.1 as 0.1000000000000000055, which is wrong for money.
    purchase_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2, asdecimal=True), nullable=False
    )
    fuel_type: Mapped[str] = mapped_column(String(50), nullable=False)
