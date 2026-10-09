import httpx

from tests.factories import seed_week, week_params


async def seed_activity(client: httpx.AsyncClient, headers: dict) -> str:
    await seed_week(client, headers)
    await client.post(
        "/api/holidays",
        json={"holiday_date": "2026-10-20", "description": "Office holiday"},
        headers=headers,
    )
    report = await client.post("/api/reports", json=week_params(label="Week 37"), headers=headers)
    report_id = report.json()["data"]["report_id"]
    await client.patch(
        f"/api/reports/{report_id}/employees/10003/review",
        json={"reviewed": True, "note": "Checked"},
        headers=headers,
    )
    await client.post(
        "/api/reports/export", json={"report_id": report_id, "format": "xlsx"}, headers=headers
    )
    return report_id


async def actions(client: httpx.AsyncClient, headers: dict, **params: object) -> list[str]:
    response = await client.get("/api/activity", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [item["action"] for item in response.json()["data"]]


class TestActivity:
    async def test_lists_latest_first_with_actor_and_details(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        await seed_activity(client, auth_headers)

        response = await client.get("/api/activity", headers=auth_headers)

        body = response.json()
        assert body["total"] == 6
        assert [item["action"] for item in body["data"]] == [
            "report_exported",
            "review_updated",
            "report_saved",
            "holiday_created",
            "punch_import_completed",
            "roster_version_created",
        ]
        punch_event = body["data"][4]
        assert punch_event["actor"] == "tcg hr"
        assert punch_event["entity_type"] == "punch_import"
        assert punch_event["details"]["added"] == 9
        assert punch_event["details"]["date_from"] == "2026-09-07"
        review = body["data"][1]
        assert review["employee_code"] == "10003"
        assert review["details"]["reviewed"] is True
        assert review["details"]["previous_reviewed"] is False

    async def test_filters(self, client: httpx.AsyncClient, auth_headers: dict) -> None:
        report_id = await seed_activity(client, auth_headers)

        assert await actions(client, auth_headers, action="holiday_created") == ["holiday_created"]
        assert await actions(client, auth_headers, entity_type="roster_version") == [
            "roster_version_created"
        ]
        assert await actions(client, auth_headers, report_id=report_id) == [
            "report_exported",
            "review_updated",
            "report_saved",
        ]
        assert await actions(client, auth_headers, employee_code=" 10003 ") == ["review_updated"]
        assert await actions(client, auth_headers, sort_order="oldest", limit=1) == [
            "roster_version_created"
        ]
        assert (
            len(await actions(client, auth_headers, date_from="2020-01-01", date_to="2099-01-01"))
            == 6
        )
        assert await actions(
            client, auth_headers, sort_by="action", sort_order="a_to_z", limit=1
        ) == ["holiday_created"]

    async def test_reversed_range_returns_400(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/activity",
            params={"date_from": "2026-09-10", "date_to": "2026-09-01"},
            headers=auth_headers,
        )

        assert response.status_code == 400

    async def test_unknown_action_returns_422(
        self, client: httpx.AsyncClient, auth_headers: dict
    ) -> None:
        response = await client.get(
            "/api/activity", params={"action": "made_up"}, headers=auth_headers
        )

        assert response.status_code == 422
