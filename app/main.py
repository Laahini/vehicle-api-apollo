"""HTTP layer of the Vehicle API.

This file reads requests, decides status codes and returns responses.
It never talks to the database directly (that is repository.py) and
never holds field rules (that is schemas.py).

Every request with a body passes two gates:
    1. read_json_object  -> can the body be read as a JSON object?
                            If not, 400 Bad Request.
    2. model_validate    -> does every field follow the rules?
                            If not, 422 Unprocessable Entity.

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

# Where the data lives when no other database is given.
# "./vehicles.db" is a SQLite file in the folder the server runs from.
DEFAULT_DB_URL = "sqlite:///./vehicles.db"


# ---------------------------------------------------------------------
# Gate 1: body parsing (decides 400)
# ---------------------------------------------------------------------


def _reject_constant(name: str) -> Any:
    """Refuse NaN, Infinity and -Infinity.

    Python's json module accepts these words, but they are not valid
    JSON, so a body containing them should be a 400.
    """
    raise ValueError(f"invalid JSON constant {name}")


async def read_json_object(request: Request) -> dict[str, Any]:
    """Return the body as a dict, or raise a 400.

    This only checks that the body is a JSON object. Whether each
    field is valid is checked next, by the schemas (gate 2).
    """
    # Raw bytes. "await" because reading from the network can wait.
    raw = await request.body()

    # Nothing sent, or only spaces and newlines.
    if not raw.strip():
        raise ApiError(400, "Request body is empty")

    try:
        # parse_float=Decimal: 27500.50 arrives as an exact decimal,
        # not a float, so the price never picks up rounding errors.
        payload = json.loads(
            raw, parse_float=Decimal, parse_constant=_reject_constant
        )
    except (ValueError, UnicodeDecodeError) as exc:
        # ValueError: broken JSON, e.g. '{"vin": '.
        # UnicodeDecodeError: the bytes are not text at all.
        raise ApiError(
            400,
            "Request body is not valid JSON",
            [{"field": "body", "issue": str(exc)}],
        ) from exc

    # Valid JSON, but a list, string or number can never be a vehicle.
    if not isinstance(payload, dict):
        raise ApiError(
            400,
            "Request body must be a JSON object",
            [{"field": "body", "issue": "expected a JSON object"}],
        )
    return payload


# ---------------------------------------------------------------------
# Small helpers shared by the routes
# ---------------------------------------------------------------------


def to_out(vehicle: Vehicle) -> VehicleOut:
    """Turn a database row into the response model.

    FastAPI then serializes it to JSON (the price becomes a number).
    """
    return VehicleOut.model_validate(vehicle)


def find_or_404(db: Session, vin: str) -> Vehicle:
    """Look up a vehicle by VIN, or raise a 404.

    GET, PUT and DELETE on /vehicle/{vin} all start with this.
    """
    vehicle = repository.get_vehicle(db, vin)
    if vehicle is None:
        raise ApiError(404, f"Vehicle with VIN '{vin}' not found")
    return vehicle


def body_docs(schema: type[BaseModel]) -> dict[str, Any]:
    """Tell the /docs page what request body a route expects.

    Only affects documentation, not behavior. Because we read the body
    by hand in read_json_object, FastAPI cannot see it on its own, and
    without this the docs page would show "No parameters".
    """
    return {
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": schema.model_json_schema()}
            },
        }
    }


# ---------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------


def create_app(database_url: str | None = None) -> FastAPI:
    """Build and return the FastAPI app.

    It is a function (not a single global) so each test can build its
    own app pointed at its own temporary database.
    """
    # Which database: the argument (tests), else the DATABASE_URL
    # environment variable, else the default vehicles.db file.
    url = database_url or os.environ.get("DATABASE_URL") or DEFAULT_DB_URL
    engine = build_engine(url)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # Code before "yield" runs once when the server starts.
        init_db(engine)  # create the vehicle table if it is missing
        yield
        # Code after "yield" runs once when the server stops.
        engine.dispose()  # close all database connections

    app = FastAPI(title="Vehicle Service", lifespan=lifespan)

    # Make every error come back in the same JSON shape (errors.py).
    register_error_handlers(app)

    def get_db() -> Iterator[Session]:
        # One database session per request, closed when it finishes.
        yield from session_scope(session_factory)

    # Dependency injection: any route parameter typed DbSession gets a
    # fresh session from get_db automatically.
    DbSession = Annotated[Session, Depends(get_db)]

    # -----------------------------------------------------------------
    # Routes
    # -----------------------------------------------------------------

    @app.get("/vehicle")
    def list_all(db: DbSession) -> list[VehicleOut]:
        """GET /vehicle -> 200 with every vehicle, ordered by id."""
        return [to_out(v) for v in repository.list_vehicles(db)]

    @app.post(
        "/vehicle",
        status_code=201,
        openapi_extra=body_docs(VehicleCreate),
    )
    async def create(
        request: Request, response: Response, db: DbSession
    ) -> VehicleOut:
        """POST /vehicle -> 201 with the new vehicle and its id."""
        payload = await read_json_object(request)  # gate 1: 400
        data = VehicleCreate.model_validate(payload)  # gate 2: 422

        try:
            vehicle = repository.create_vehicle(db, data)
        except repository.DuplicateVinError as exc:
            # The spec groups this with "other validation failures",
            # so it is a 422 (409 Conflict would be the other option).
            raise ApiError(
                422,
                "Vehicle failed validation",
                [{"field": "vin", "issue": "VIN already exists"}],
            ) from exc

        # REST convention for 201: point to where the new record lives.
        response.headers["Location"] = f"/vehicle/{vehicle.vin}"
        return to_out(vehicle)

    @app.get("/vehicle/{vin}")
    def get_one(vin: str, db: DbSession) -> VehicleOut:
        """GET /vehicle/{vin} -> 200 with one vehicle, or 404."""
        return to_out(find_or_404(db, vin))

    @app.put("/vehicle/{vin}", openapi_extra=body_docs(VehicleUpdate))
    async def update(vin: str, request: Request, db: DbSession) -> VehicleOut:
        """PUT /vehicle/{vin} -> 200 with the updated vehicle."""
        # Check the body before the lookup, so a bad body is a 400 or
        # 422 even when the VIN in the URL does not exist.
        payload = await read_json_object(request)  # gate 1: 400
        data = VehicleUpdate.model_validate(payload)  # gate 2: 422

        vehicle = find_or_404(db, vin)  # 404 if it does not exist

        # The VIN is the vehicle's identity. The body may repeat it,
        # but it may not change it.
        if data.vin is not None and data.vin != vehicle.vin:
            raise ApiError(
                422,
                "Vehicle failed validation",
                [{"field": "vin", "issue": "must match the URL VIN"}],
            )
        return to_out(repository.update_vehicle(db, vehicle, data))

    @app.delete("/vehicle/{vin}", status_code=204)
    def delete(vin: str, db: DbSession) -> Response:
        """DELETE /vehicle/{vin} -> 204 with no body, or 404."""
        repository.delete_vehicle(db, find_or_404(db, vin))
        # A 204 response must not have a body, so return an empty one.
        return Response(status_code=204)

    @app.get("/health")
    def health() -> dict[str, str]:
        """GET /health -> quick check that the server is up."""
        return {"status": "ok"}

    return app


# The app uvicorn runs: "uvicorn app.main:app" means this variable.
app = create_app()
