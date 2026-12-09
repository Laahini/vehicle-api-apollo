"""Every database read and write lives in this file.

Routes call these functions and never write queries themselves. That
keeps database code in one place: switching databases or changing a
query only touches this file.

All queries go through SQLAlchemy, which sends values as bound
parameters, so user input can never be spliced into SQL (no SQL
injection).
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Vehicle
from app.schemas import VehicleCreate, VehicleUpdate


class DuplicateVinError(Exception):
    """Raised when the VIN already exists, in any letter case.

    A custom error so the route does not need to know anything about
    database exceptions.
    """


def list_vehicles(db: Session) -> list[Vehicle]:
    """Return every vehicle, oldest first."""
    # Order by id so the list comes back in the same order every time.
    stmt = select(Vehicle).order_by(Vehicle.id)
    return list(db.scalars(stmt))


def get_vehicle(db: Session, vin: str) -> Vehicle | None:
    """Return the vehicle with this VIN, or None if there is none."""
    # VINs are always stored uppercase, so uppercasing the input makes
    # the lookup ignore case. Comparing the column directly also lets
    # the database use its index (UPPER(vin) = ... would not).
    stmt = select(Vehicle).where(Vehicle.vin == vin.strip().upper())
    return db.scalars(stmt).first()


def create_vehicle(db: Session, data: VehicleCreate) -> Vehicle:
    """Insert a new vehicle and return it with its new id.

    Raises DuplicateVinError if the VIN is already taken.
    """
    # model_dump() turns the validated model into a dict, and **
    # passes it as keyword arguments: Vehicle(vin=..., ...).
    vehicle = Vehicle(**data.model_dump())
    db.add(vehicle)
    try:
        # The unique index on vin is checked here, by the database.
        db.commit()
    except IntegrityError as exc:
        # Undo the failed insert so the session can still be used.
        db.rollback()
        # Letting the database decide (instead of checking first) also
        # covers two requests racing to insert the same VIN.
        raise DuplicateVinError(data.vin) from exc
    # Reload the row so it has the id the database assigned.
    db.refresh(vehicle)
    return vehicle


def update_vehicle(
    db: Session, vehicle: Vehicle, data: VehicleUpdate
) -> Vehicle:
    """Overwrite every attribute of an existing vehicle (a full PUT)."""
    # Copy each new value onto the row. The VIN is left out because it
    # is the vehicle's identity, and the id is never in the body.
    for field, value in data.model_dump(exclude={"vin"}).items():
        setattr(vehicle, field, value)
    db.commit()
    db.refresh(vehicle)
    return vehicle


def delete_vehicle(db: Session, vehicle: Vehicle) -> None:
    """Delete a vehicle that the caller already looked up."""
    db.delete(vehicle)
    db.commit()
