import httpx
from fastapi import FastAPI

from app.main import create_app


async def test_not_found_uses_error_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "NOT_FOUND"
    assert error["request_id"] == response.headers["x-request-id"]
    assert error["request_id"].startswith("req_")


async def test_validation_errors_do_not_echo_values(client: httpx.AsyncClient) -> None:
    secret = "tiny-pw"
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "full_name": "X", "password": secret},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert {d["field"] for d in body["error"]["details"]} == {"email", "password"}
    assert secret not in response.text


async def test_client_request_id_is_propagated_when_safe(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/health/live", headers={"X-Request-ID": "trace_abcdef123"})
    assert response.headers["x-request-id"] == "trace_abcdef123"

    response = await client.get(
        "/api/v1/health/live", headers={"X-Request-ID": "bad id\r\ninjected"}
    )
    assert response.headers["x-request-id"].startswith("req_")


async def test_security_headers(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/health/live")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


async def test_unhandled_errors_hide_details() -> None:
    app: FastAPI = create_app()

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("database password is hunter2")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        response = await c.get("/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["request_id"] == response.headers["x-request-id"]
    assert "hunter2" not in response.text
    assert "Traceback" not in response.text
