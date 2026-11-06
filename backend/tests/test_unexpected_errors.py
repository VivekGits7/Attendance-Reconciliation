import httpx
import pytest

HOLIDAY_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
REPORT_ID = "2d4f6a8c-0e1f-4a2b-9c3d-4e5f6a7b8c9d"
WEEK = {"date_from": "2026-09-07", "date_to": "2026-09-13"}
FILES = {"file": ("upload.csv", b"a,b\n1,2\n", "text/csv")}
SECRET = "internal detail that must never reach the client"

CASES = [
    (
        "POST",
        "/api/roster/preview",
        "app.roster.router.preview_roster",
        {"data": {"effective_from": "2026-09-01"}, "files": FILES},
    ),
    (
        "POST",
        "/api/roster/versions",
        "app.roster.router.save_roster",
        {"data": {"effective_from": "2026-09-01"}, "files": FILES},
    ),
    ("GET", "/api/roster/versions", "app.roster.router.list_versions", {}),
    ("GET", "/api/roster/employees", "app.roster.router.list_employees", {}),
    ("GET", "/api/roster/managers", "app.roster.router.list_managers", {}),
    (
        "POST",
        "/api/punches/imports/preview",
        "app.punch.router.preview_punches",
        {"files": FILES},
    ),
    ("POST", "/api/punches/imports", "app.punch.router.import_punches", {"files": FILES}),
    ("GET", "/api/punches/imports", "app.punch.router.list_imports", {}),
    ("GET", "/api/punches", "app.punch.router.list_punches", {}),
    ("GET", "/api/punches/unmatched", "app.punch.router.list_unmatched", {}),
    ("GET", "/api/holidays", "app.holiday.router.list_holidays", {}),
    (
        "POST",
        "/api/holidays",
        "app.holiday.router.create_holiday",
        {"json": {"holiday_date": "2026-10-20", "description": "Holiday"}},
    ),
    ("DELETE", f"/api/holidays/{HOLIDAY_ID}", "app.holiday.router.delete_holiday", {}),
    ("GET", "/api/reports/dashboard", "app.report.router.dashboard", {"params": WEEK}),
    ("GET", "/api/reports/employees", "app.report.router.employee_rows", {"params": WEEK}),
    (
        "GET",
        "/api/reports/employees/10001/days",
        "app.report.router.employee_days",
        {"params": WEEK},
    ),
    ("GET", "/api/reports/managers", "app.report.router.manager_rows", {"params": WEEK}),
    ("POST", "/api/reports", "app.report.router.save_report", {"json": WEEK}),
    ("GET", "/api/reports", "app.report.router.list_saved_reports", {}),
    (
        "PATCH",
        f"/api/reports/{REPORT_ID}/employees/10001/review",
        "app.report.router.update_review",
        {"json": {"reviewed": True}},
    ),
    ("POST", "/api/reports/export", "app.report.router.export_report", {"json": WEEK}),
    ("GET", "/api/reports/monthly-trend", "app.report.router.monthly_rows", {}),
    ("GET", "/api/reports/filter-options", "app.report.router.filter_options", {"params": WEEK}),
    ("GET", "/api/reports/data-errors", "app.report.router.data_errors", {"params": WEEK}),
    (
        "POST",
        f"/api/reports/{REPORT_ID}/manager-packs",
        "app.report.router.manager_packs",
        {},
    ),
    (
        "POST",
        f"/api/reports/{REPORT_ID}/actions/import",
        "app.report.router.import_actions",
        {"files": {"files": FILES["file"]}},
    ),
    (
        "GET",
        "/api/remarks",
        "app.remark.router.list_remarks",
        {"params": {"roster_month": "2026-11-01"}},
    ),
    ("GET", "/api/remarks/keywords", "app.remark.router.list_keywords", {}),
    (
        "POST",
        "/api/remarks/keywords",
        "app.remark.router.create_keyword",
        {"json": {"keyword": "HPL", "category": "onsite"}},
    ),
    (
        "PUT",
        "/api/remarks/overrides",
        "app.remark.router.save_override",
        {"json": {"roster_month": "2026-11-01", "employee_code": "1", "category": "leave"}},
    ),
    ("GET", "/api/activity", "app.activity.router.list_activity", {}),
    ("POST", "/api/auth/logout", "app.auth.router.revoke_access_token", {}),
]


def explode(*args: object, **kwargs: object) -> None:
    raise RuntimeError(SECRET)


@pytest.mark.parametrize(
    "method,path,target,options", CASES, ids=[f"{case[0]} {case[1]}" for case in CASES]
)
async def test_unexpected_errors_return_generic_500(
    client: httpx.AsyncClient,
    auth_headers: dict,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    target: str,
    options: dict,
) -> None:
    monkeypatch.setattr(target, explode)

    response = await client.request(method, path, headers=auth_headers, **options)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "DATABASE_ERROR"
    assert SECRET not in response.text


async def test_login_lookup_failing_returns_generic_500(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.auth.router.User.find_by_email", explode)

    response = await client.post(
        "/api/auth/login", data={"username": "tcg.hr@example.com", "password": "SecurePass123"}
    )

    assert response.status_code == 500
    assert SECRET not in response.text
