import asyncpg
import httpx
import pytest

UPLOAD_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
REMOVED_ROUTES = [
    ("POST", "/api/auth/send-otp"),
    ("POST", "/api/auth/verify-otp"),
    ("POST", "/api/auth/set-password"),
    ("GET", "/api/auth/profile"),
    ("PUT", "/api/auth/profile"),
    ("GET", "/api/uploads/presigned-url"),
    ("POST", f"/api/uploads/{UPLOAD_ID}/complete"),
    ("GET", f"/api/uploads/{UPLOAD_ID}/download-url"),
    ("DELETE", f"/api/uploads/{UPLOAD_ID}"),
]
FILE_ENDPOINTS = [
    "/api/roster/preview",
    "/api/roster/versions",
    "/api/punches/imports/preview",
    "/api/punches/imports",
]


async def test_health_check_returns_healthy_database(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["data"] == {"status": "healthy", "database": "connected"}


async def test_root_returns_app_name(client: httpx.AsyncClient) -> None:
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json()["data"]["app_name"] == "Attendance Reconciliation API Test"


async def test_db_connection_points_at_test_database(db_conn: asyncpg.Connection) -> None:
    name = await db_conn.fetchval("SELECT current_database()")

    assert "test" in name


async def test_rows_written_in_one_test_are_rolled_back(db_conn: asyncpg.Connection) -> None:
    count = await db_conn.fetchval("SELECT count(*) FROM roster_versions")

    assert count == 0


async def test_unknown_route_returns_standard_404(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json()["success"] is False


async def test_openapi_lists_every_planned_endpoint(client: httpx.AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]

    expected = {
        "/api/roster/preview",
        "/api/roster/versions",
        "/api/roster/employees",
        "/api/roster/managers",
        "/api/punches/imports/preview",
        "/api/punches/imports",
        "/api/punches",
        "/api/punches/unmatched",
        "/api/holidays",
        "/api/holidays/{holiday_id}",
        "/api/reports/dashboard",
        "/api/reports/employees",
        "/api/reports/employees/{employee_code}/days",
        "/api/reports/managers",
        "/api/reports",
        "/api/reports/{report_id}/employees/{employee_code}/review",
        "/api/reports/export",
        "/api/activity",
    }
    assert expected <= set(paths)
    assert "/api/auth/signup" not in paths
    assert not [path for path in paths if path.startswith("/api/uploads")]
    assert {"/api/auth/send-otp", "/api/auth/profile"}.isdisjoint(paths)


@pytest.mark.parametrize("method,path", REMOVED_ROUTES, ids=[" ".join(r) for r in REMOVED_ROUTES])
async def test_removed_routes_return_404(
    client: httpx.AsyncClient, auth_headers: dict, method: str, path: str
) -> None:
    response = await client.request(method, path, headers=auth_headers)

    assert response.status_code == 404


async def test_file_endpoints_take_multipart_uploads(client: httpx.AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]

    for path in FILE_ENDPOINTS:
        content = paths[path]["post"]["requestBody"]["content"]
        assert list(content) == ["multipart/form-data"], path


async def test_export_is_documented_as_a_file_download(client: httpx.AsyncClient) -> None:
    export = (await client.get("/openapi.json")).json()["paths"]["/api/reports/export"]["post"]

    content = export["responses"]["200"]["content"]
    assert set(content) == {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/csv",
    }
    assert "Content-Disposition" in export["responses"]["200"]["headers"]
