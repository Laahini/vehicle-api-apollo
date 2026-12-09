"""HTTP layer. Routes, body parsing and app wiring.

Run locally with
    uvicorn app.main:app --reload
"""

import json
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import repository
from app.database import (
    build_engine,
    init_db,
    make_session_factory,
    session_scope,
)
from app.errors import ApiError, register_error_handlers
from app.models import Vehicle
from app.schemas import VehicleCreate, VehicleOut, VehicleUpdate

# SQLite file in the working folder unless overridden
DEFAULT_DB_URL = "sqlite:///./vehicles.db"


# ---- Body parsing (the 400 step) ----


def _reject_constant(name: str) -> Any:
    # Python's json accepts NaN and Infinity, real JSON does not
    raise ValueError(f"invalid JSON constant {name}")


async def read_json_object(request: Request) -> dict[str, Any]:
    """Can the body be read as a JSON object at all?
    If not, the client gets 400 Bad Request.

    Field checks happen after this, in the schemas. Any
    ValidationError they raise becomes a 422 (see errors.py).
    """
    raw = await request.body()
    if not raw.strip():
        raise ApiError(400, "Request body is empty")

    try:
        # parse_float=Decimal keeps prices exact (no 0.1 drift)
        payload = json.loads(
            raw, parse_float=Decimal, parse_constant=_reject_constant
        )
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(
            400,
            "Request body is not valid JSON",
            [{"field": "body", "issue": str(exc)}],
        ) from exc

    # A list, string or number can never represent a Vehicle
    if not isinstance(payload, dict):
        raise ApiError(
            400,
            "Request body must be a JSON object",
            [{"field": "body", "issue": "expected a JSON object"}],
        )
    return payload


# ---- Helpers ----


def to_out(vehicle: Vehicle) -> VehicleOut:
    # FastAPI serializes this, turning Decimal into a number
    return VehicleOut.model_validate(vehicle)


def find_or_404(db: Session, vin: str) -> Vehicle:
    vehicle = repository.get_vehicle(db, vin)
    if vehicle is None:
        raise ApiError(404, f"Vehicle with VIN '{vin}' not found")
    return vehicle


def body_docs(schema: type[BaseModel]) -> dict[str, Any]:
    """Describe the JSON body in the /docs page.

    We read the body by hand (to split 400 from 422), so
    FastAPI cannot see it. This tells /docs what to show.
    """
    return {
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": schema.model_json_schema()}
            },
        }
    }


# ---- App factory ----


def create_app(database_url: str | None = None) -> FastAPI:
    """Build the app. Tests pass their own database URL."""
    # Use the argument, else the env var, else the default
    url = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DB_URL
    engine = build_engine(url)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        init_db(engine)  # create the table on startup
        yield
        engine.dispose()  # close connections on shutdown

    app = FastAPI(title="Vehicle Service", lifespan=lifespan)
    register_error_handlers(app)

    def get_db() -> Iterator[Session]:
        yield from session_scope(session_factory)

    # Each route gets its own session, closed after the request
    DbSession = Annotated[Session, Depends(get_db)]

    # ---- Routes ----

    @app.get("/vehicle")
    def list_all(db: DbSession) -> list[VehicleOut]:
        return [to_out(v) for v in repository.list_vehicles(db)]

    @app.post(
        "/vehicle",
        status_code=201,
        openapi_extra=body_docs(VehicleCreate),
    )
    async def create(
        request: Request, response: Response, db: DbSession
    ) -> VehicleOut:
        payload = await read_json_object(request)  # 400 if bad JSON
        data = VehicleCreate.model_validate(payload)  # 422 if bad
        try:
            vehicle = repository.create_vehicle(db, data)
        except repository.DuplicateVinError as exc:
            # Spec treats this as a validation failure, so 422
            raise ApiError(
                422,
                "Vehicle failed validation",
                [{"field": "vin", "issue": "VIN already exists"}],
            ) from exc
        response.headers["Location"] = f"/vehicle/{vehicle.vin}"
        return to_out(vehicle)

    @app.get("/vehicle/{vin}")
    def get_one(vin: str, db: DbSession) -> VehicleOut:
        return to_out(find_or_404(db, vin))

    @app.put("/vehicle/{vin}", openapi_extra=body_docs(VehicleUpdate))
    async def update(vin: str, request: Request, db: DbSession) -> VehicleOut:
        # Check the body first, so a bad body is a 400 or 422
        # even if the VIN in the URL does not exist
        payload = await read_json_object(request)
        data = VehicleUpdate.model_validate(payload)

        vehicle = find_or_404(db, vin)

        # The VIN is the identity and cannot be changed by PUT
        if data.vin is not None and data.vin != vehicle.vin:
            raise ApiError(
                422,
                "Vehicle failed validation",
                [{"field": "vin", "issue": "must match the URL VIN"}],
            )
        return to_out(repository.update_vehicle(db, vehicle, data))

    @app.delete("/vehicle/{vin}", status_code=204)
    def delete(vin: str, db: DbSession) -> Response:
        repository.delete_vehicle(db, find_or_404(db, vin))
        return Response(status_code=204)  # 204 has no body

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


# Module level app for uvicorn
app = create_app()
