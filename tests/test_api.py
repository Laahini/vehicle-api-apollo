"""Component tests. Real app, real SQLite, HTTP through TestClient."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

VIN = "1HGCM82633A004352"


def post_raw(client, body: str):
    return client.post(
        "/vehicle",
        content=body,
        headers={"Content-Type": "application/json"},
    )


def assert_error_shape(resp, status: int) -> dict:
    """Every error must be JSON with the same keys."""
    assert resp.status_code == status
    assert resp.headers["content-type"].startswith("application/json")
    body = resp.json()
    assert body["status"] == status
    assert {"error", "message", "details"} <= body.keys()
    return body


# ---- Happy path CRUD ----


def test_list_starts_empty(client):
    resp = client.get("/vehicle")
    assert resp.status_code == 200
    assert resp.json() == []


def test_create_returns_201_with_id(client, vehicle_payload):
    resp = client.post("/vehicle", json=vehicle_payload)
    assert resp.status_code == 201
    body = resp.json()
    assert isinstance(body["id"], int)
    assert body["vin"] == VIN
    assert body["purchase_price"] == 27500.5
    assert resp.headers["location"] == f"/vehicle/{VIN}"


def test_get_list_and_one(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    assert len(client.get("/vehicle").json()) == 1
    resp = client.get(f"/vehicle/{VIN}")
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "Accord"


def test_get_is_case_insensitive(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    assert client.get(f"/vehicle/{VIN.lower()}").status_code == 200


def test_put_updates_record(client, vehicle_payload):
    created = client.post("/vehicle", json=vehicle_payload).json()
    vehicle_payload["horse_power"] = 300
    vehicle_payload["purchase_price"] = 30000
    resp = client.put(f"/vehicle/{VIN}", json=vehicle_payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["horse_power"] == 300
    assert body["id"] == created["id"]  # identity unchanged
    # Change is persisted, not just echoed
    assert client.get(f"/vehicle/{VIN}").json()["horse_power"] == 300


def test_put_without_vin_in_body(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    del vehicle_payload["vin"]
    resp = client.put(f"/vehicle/{VIN.lower()}", json=vehicle_payload)
    assert resp.status_code == 200


def test_delete_returns_204_no_body(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    resp = client.delete(f"/vehicle/{VIN}")
    assert resp.status_code == 204
    assert resp.content == b""
    assert client.get(f"/vehicle/{VIN}").status_code == 404


# ---- 400 Bad Request (cannot parse as a Vehicle) ----


@pytest.mark.parametrize(
    "body",
    [
        "{not json",  # broken syntax
        "",  # empty body
        "[1, 2, 3]",  # JSON but not an object
        '"a string"',
        "42",
        '{"purchase_price": NaN}',  # not legal JSON
    ],
)
def test_unparseable_body_is_400(client, body):
    assert_error_shape(post_raw(client, body), 400)


def test_put_unparseable_body_is_400(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    resp = client.put(
        f"/vehicle/{VIN}",
        content="{oops",
        headers={"Content-Type": "application/json"},
    )
    assert_error_shape(resp, 400)


# ---- 422 Unprocessable Entity (parsed, but invalid) ----


def test_null_fields_are_422_and_listed(client, vehicle_payload):
    vehicle_payload["horse_power"] = None
    vehicle_payload["fuel_type"] = None
    body = assert_error_shape(
        client.post("/vehicle", json=vehicle_payload), 422
    )
    fields = {d["field"] for d in body["details"]}
    assert {"horse_power", "fuel_type"} <= fields


def test_wrong_types_are_422(client, vehicle_payload):
    vehicle_payload["model_year"] = "twenty"
    assert_error_shape(client.post("/vehicle", json=vehicle_payload), 422)


def test_empty_object_is_422(client):
    body = assert_error_shape(client.post("/vehicle", json={}), 422)
    assert len(body["details"]) == 8  # every field reported


def test_duplicate_vin_any_case_is_422(client, vehicle_payload):
    assert client.post("/vehicle", json=vehicle_payload).status_code == 201
    vehicle_payload["vin"] = VIN.lower()
    body = assert_error_shape(
        client.post("/vehicle", json=vehicle_payload), 422
    )
    assert body["details"][0]["field"] == "vin"
    assert len(client.get("/vehicle").json()) == 1


def test_put_vin_mismatch_is_422(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    vehicle_payload["vin"] = "DIFFERENTVIN1"
    assert_error_shape(
        client.put(f"/vehicle/{VIN}", json=vehicle_payload), 422
    )


def test_put_invalid_fields_is_422(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    vehicle_payload["horse_power"] = -10
    assert_error_shape(
        client.put(f"/vehicle/{VIN}", json=vehicle_payload), 422
    )


# ---- 404 / 405 ----


def test_get_missing_is_404(client):
    assert_error_shape(client.get("/vehicle/NOPE123"), 404)


def test_put_missing_is_404(client, vehicle_payload):
    assert_error_shape(
        client.put("/vehicle/NOPE123", json=vehicle_payload), 404
    )


def test_delete_missing_is_404(client):
    assert_error_shape(client.delete("/vehicle/NOPE123"), 404)


def test_unknown_route_is_json_404(client):
    assert_error_shape(client.get("/cars"), 404)


def test_wrong_method_is_json_405(client):
    assert_error_shape(client.patch("/vehicle"), 405)


def test_price_is_exact(client, vehicle_payload):
    # 0.1 + 0.2 style float drift must not happen
    vehicle_payload["purchase_price"] = 19999.99
    client.post("/vehicle", json=vehicle_payload)
    price = client.get(f"/vehicle/{VIN}").json()["purchase_price"]
    assert price == 19999.99


def test_sql_injection_in_path_is_harmless(client, vehicle_payload):
    client.post("/vehicle", json=vehicle_payload)
    resp = client.get("/vehicle/' OR '1'='1")
    assert resp.status_code == 404
    assert len(client.get("/vehicle").json()) == 1


def test_data_persists_across_restarts(tmp_path, vehicle_payload):
    # File backed DB, two separate app instances
    url = f"sqlite:///{tmp_path / 'test.db'}"
    with TestClient(create_app(url)) as first:
        first.post("/vehicle", json=vehicle_payload)
    with TestClient(create_app(url)) as second:
        assert second.get(f"/vehicle/{VIN}").status_code == 200


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_docs_show_request_bodies(client):
    # /docs must let graders "Try it out" with a real body
    spec = client.get("/openapi.json").json()
    for method in ("post", "put"):
        path = "/vehicle" if method == "post" else "/vehicle/{vin}"
        body = spec["paths"][path][method]["requestBody"]
        schema = body["content"]["application/json"]["schema"]
        assert "horse_power" in schema["properties"]
        assert schema["examples"][0]["vin"] == "1HGCM82633A004352"
