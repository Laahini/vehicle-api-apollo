# Vehicle Service

A small REST API that stores Vehicle records in a database and exposes full CRUD access over HTTP.

Built with Python 3.11+, FastAPI, SQLAlchemy 2 and SQLite. Tests run with pytest.

## Quick start

You need Python 3.11 or newer and `make`. Everything else is installed into a local virtualenv:

```bash
make install   # create .venv and install dependencies
make test      # run unit and component tests
make run       # start the API on http://localhost:8000
```

Interactive API docs are served at `http://localhost:8000/docs` once the server is running.

Without `make` the same steps are:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/uvicorn app.main:app --reload
```

## API

| Method | Path | Success | Notes |
|---|---|---|---|
| GET | `/vehicle` | 200 | List every vehicle ordered by id |
| POST | `/vehicle` | 201 | Create a vehicle and return it with its new `id` and a `Location` header |
| GET | `/vehicle/{vin}` | 200 | Fetch one vehicle |
| PUT | `/vehicle/{vin}` | 200 | Replace every attribute of an existing vehicle |
| DELETE | `/vehicle/{vin}` | 204 | Delete a vehicle and return no body |
| GET | `/health` | 200 | Liveness probe |

VIN lookups in the URL are case insensitive.

### Vehicle JSON

```json
{
  "vin": "1HGCM82633A004352",
  "manufacturer_name": "Honda",
  "description": "Silver sedan, one owner",
  "horse_power": 240,
  "model_name": "Accord",
  "model_year": 2023,
  "purchase_price": 27500.50,
  "fuel_type": "Gasoline"
}
```

Responses add an `id` field, the unique identifier the system assigns on insert.

### Example requests

```bash
curl -X POST localhost:8000/vehicle \
  -H 'Content-Type: application/json' \
  -d '{"vin":"1HGCM82633A004352","manufacturer_name":"Honda","description":"Sedan","horse_power":240,"model_name":"Accord","model_year":2023,"purchase_price":27500.50,"fuel_type":"Gasoline"}'

curl localhost:8000/vehicle/1hgcm82633a004352
curl -X DELETE localhost:8000/vehicle/1HGCM82633A004352
```

## Validation rules

Every field is required and `null` is never accepted.

| Field | Rule |
|---|---|
| `vin` | 1 to 17 letters or digits. Trimmed and stored uppercase. Unique regardless of case |
| `manufacturer_name` | Non blank string up to 100 chars |
| `description` | Non blank string up to 1000 chars |
| `horse_power` | Integer from 1 to 10000 |
| `model_name` | Non blank string up to 100 chars |
| `model_year` | Integer from 1886 to next calendar year |
| `purchase_price` | Number from 0 with at most 2 decimal places and 12 digits |
| `fuel_type` | Non blank string up to 50 chars |

Types are strict. `"240"` is not an integer and `true` is not a number. Unknown fields are rejected so typos never pass silently.

On `PUT` the `vin` field may be left out. If it is present it must match the VIN in the URL because the VIN is the record's identity and cannot be changed.

## Errors

All errors share one JSON shape:

```json
{
  "status": 422,
  "error": "Unprocessable Content",
  "message": "Vehicle failed validation",
  "details": [
    {"field": "horse_power", "issue": "Input should be greater than 0"}
  ]
}
```

| Status | When |
|---|---|
| 400 | Body is empty, is not valid JSON, contains `NaN` or `Infinity`, or is not a JSON object |
| 404 | No vehicle has that VIN, or the route does not exist |
| 405 | The method is not supported on that path |
| 422 | Body is a JSON object but a field is missing, null, the wrong type, out of range, unknown, or the VIN already exists |
| 500 | Unexpected failure. No stack trace or SQL is ever returned |

A duplicate VIN returns 422 rather than 409 because the spec groups it with other validation failures.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./vehicles.db` | Any SQLAlchemy URL |

The table is created automatically on startup.

## Project layout

```
app/
  main.py        routes, JSON body parsing, app factory
  schemas.py     request and response models with all validation
  repository.py  every database read and write
  models.py      SQLAlchemy table definition
  database.py    engine and session setup
  errors.py      shared error type and JSON error handlers
tests/
  test_schemas.py  unit tests for field validation
  test_api.py      component tests through real HTTP and SQLite
```

Requests flow one way. `main.py` parses the body, `schemas.py` validates it, `repository.py` talks to the database. Routes never write SQL.

## Design notes

* **400 vs 422:** The body is parsed by hand before validation. If it cannot be read as a JSON object the request stops with 400. Only a real JSON object reaches field validation, where problems become 422.
* **Case insensitive VINs:** VINs are uppercased on the way in and the column uses `COLLATE NOCASE` with a unique index. The database enforces uniqueness, so two concurrent requests with the same VIN cannot both succeed.
* **Exact money:** JSON decimals are parsed straight into `Decimal` and stored as `NUMERIC(12,2)`, so prices never pick up float rounding errors.
* **Safety:** All queries are parameterized through the ORM, so SQL injection is not possible. Unknown fields are rejected. Internal errors never leak stack traces or SQL.
