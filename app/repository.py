"""All database reads and writes live here.

Routes never build SQL. The ORM always binds parameters,
so user input can never be spliced into a query string.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Vehicle
from app.schemas import VehicleCreate, VehicleUpdate


class DuplicateVinError(Exception):
    """Raised when a VIN already exists (any letter case)."""


def list_vehicles(db: Session) -> list[Vehicle]:
    # Stable order so clients see consistent results
    stmt = select(Vehicle).order_by(Vehicle.id)
    return list(db.scalars(stmt))


def get_vehicle(db: Session, vin: str) -> Vehicle | None:
    # VINs are always stored uppercase, so uppercasing the
    # lookup key makes it case insensitive and still uses
    # the index (wrapping the column in UPPER() would not)
    stmt = select(Vehicle).where(Vehicle.vin == vin.strip().upper())
    return db.scalars(stmt).first()


def create_vehicle(db: Session, data: VehicleCreate) -> Vehicle:
    vehicle = Vehicle(**data.model_dump())
    db.add(vehicle)
    try:
        db.commit()
    except IntegrityError as exc:
        # The unique index is the source of truth, this also
        # covers two requests racing with the same VIN
        db.rollback()
        raise DuplicateVinError(data.vin) from exc
    db.refresh(vehicle)
    return vehicle


def update_vehicle(
    db: Session, vehicle: Vehicle, data: VehicleUpdate
) -> Vehicle:
    # PUT is a full replace of the attributes. The VIN and id
    # are identity and are never changed by an update.
    for field, value in data.model_dump(exclude={"vin"}).items():
        setattr(vehicle, field, value)
    db.commit()
    db.refresh(vehicle)
    return vehicle


def delete_vehicle(db: Session, vehicle: Vehicle) -> None:
    db.delete(vehicle)
    db.commit()
