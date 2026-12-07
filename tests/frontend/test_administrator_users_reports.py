"""End-to-end page/API integration for user management and reports.

The tests use isolated temporary SQLite files. Nothing modifies the main application database.
"""
import csv
import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.clients import database
from backend.routes.api import router as api_router
from backend.service import accounts, graduate_college
from frontend.routes import administrator, reports


@pytest.fixture
def admin_client(tmp_path, monkeypatch):
    monkeypatch.setenv("GDAS_DB_PATH", str(tmp_path / "admin-pages.sqlite3"))

    admin_id = database.save_user({
        "username": "admin", "email": "admin@example.test",
        "first_name": "Alex", "last_name": "Administrator",
        "phone": "5550001111", "net_id": "admin",
        "user_type": "administrator", "assigned_program_ids": [],
    })
    actor = next(user for user in database.users() if user["id"] == admin_id)
    monkeypatch.setattr(accounts, "session_user", lambda token: actor)

    program_id = database.save_program({
        "degree_name": "Software Engineering", "degree_level": "masters",
        "terms_offered": ["Fall 2027", "Spring 2028"],
        "campus_offered": ["main", "online"],
    })

    app = FastAPI()
    app.include_router(administrator.router)
    app.include_router(reports.router)
    app.include_router(api_router)
    return TestClient(app), actor, program_id


def create_account(username, role="applicant", **changes):
    record = {
        "username": username,
        "email": f"{username}@example.test",
        "first_name": username.title(),
        "last_name": "Test",
        "phone": "5550001111",
        "net_id": username,
        "user_type": role,
        "assigned_program_ids": [],
    }
    record.update(changes)
    return database.save_user(record)


def create_application(name, status, program_id, **extra):
    record = {
        "owner_id": extra.pop("owner_id", 2),
        "program_id": program_id,
        "applicant_name": name,
        "full_name": name,
        "email": "demo@example.test",
        "degree_name": "Software Engineering",
        "degree_program": "Software Engineering",
        "campus": extra.pop("campus", "main"),
        "term": extra.pop("term", "Fall 2027"),
        "status": status,
        "fields": {},
        **extra,
    }
    return database.save_application(record)


def test_manage_users_retrieves_real_accounts_and_searches(admin_client):
    client, _, _ = admin_client
    advisor_id = create_account(
        "taylor", role="advisor",
        first_name="Taylor", last_name="Advisor",
    )
    create_account("avery", role="applicant")
    response = client.get(
        "/administrator/manage-users",
        params={"q": "taylor", "user_type": "advisor"},
    )
    assert response.status_code == 200
    assert "Taylor Advisor" in " ".join(response.text.split())
    assert "Avery Test" not in response.text
    assert "1 of 1 shown" in response.text
    assert 'value="advisor"' in response.text
    assert response.headers["cache-control"] == "no-store"

    selected = client.get(
        "/administrator/manage-users",
        params={"user": advisor_id, "q": "taylor", "user_type": "advisor"},
    )
    assert selected.status_code == 200
    assert 'data-user-id="' + str(advisor_id) + '"' in selected.text
    assert "manage-users.js" in selected.text
    assert "Assigned Degree Programs" in selected.text


def test_manage_users_persists_edits_through_existing_api(admin_client):
    client, _, program_id = admin_client
    advisor_id = create_account("taylor", role="advisor")
    response = client.patch(f"/api/users/{advisor_id}", json={
        "first_name": "Updated",
        "user_type": "advisor",
        "assigned_program_ids": [program_id],
    })
    assert response.status_code == 200, response.text
    persisted = next(u for u in database.users() if u["id"] == advisor_id)
    assert persisted["first_name"] == "Updated"
    assert persisted["assigned_program_ids"] == [program_id]
    response = client.get(
        "/administrator/manage-users", params={"user": advisor_id}
    )
    assert "Updated Test" in " ".join(response.text.split())
    assert 'value="' + str(program_id) + '"' in response.text


def test_manage_users_pagination_and_permissions(admin_client):
    client, actor, _ = admin_client
    for i in range(17):
        create_account(f"student{i:02d}")
    response = client.get("/administrator/manage-users")
    assert response.status_code == 200
    assert "Page 1 of 2" in response.text
    assert "Next" in response.text
    second = client.get("/administrator/manage-users", params={"page": 2})
    assert second.status_code == 200
    assert "Page 2 of 2" in second.text
    assert "Previous" in second.text

    actor["user_type"] = "applicant"
    assert client.get("/administrator/manage-users").status_code == 403
    assert client.get("/administrator/reports").status_code == 403
    assert client.get("/administrator/reports.csv").status_code == 403


def test_reports_use_real_sqlite_records_and_saved_program_decision(admin_client):
    client, _, program_id = admin_client
    in_review = create_application("Maya Thompson", "In Review", program_id)
    create_application("Olivia Reed", "Accepted", program_id)
    create_application("Avery Bennett", "Submitted", program_id)

    with database.connect() as connection:
        graduate_college.ensure_tables(connection)
        connection.execute(
            """INSERT INTO graduate_college_decisions
            (application_id, advisor_id, decision, rationale)
            VALUES (?, 1, 'Recommend', 'Strong application')""",
            (in_review,),
        )

    current = client.get(
        "/administrator/reports",
        params={"report_type": "current-applicants", "program_id": program_id, "generate": "1"},
    )
    assert current.status_code == 200
    assert "2 records found." in " ".join(current.text.split())
    assert "Maya Thompson" in current.text
    assert "Avery Bennett" in current.text
    assert "Olivia Reed" not in current.text
    assert "Recommend" in current.text

    history = client.get(
        "/administrator/reports",
        params={"report_type": "applicant-status", "generate": "1"},
    )
    assert history.status_code == 200
    assert "3 records found." in " ".join(history.text.split())
    assert "Olivia Reed" in history.text
    assert "Accepted" in history.text

    filtered = client.get(
        "/administrator/reports",
        params={"report_type": "applicant-status", "status": "In Review",
                "decision": "Recommend", "campus": "Main", "generate": "1"},
    )
    assert "1 record found." in " ".join(filtered.text.split())
    assert "Maya Thompson" in filtered.text
    assert "Olivia Reed" not in filtered.text


def test_report_csv_matches_filters_and_updates_on_reload(admin_client):
    client, _, program_id = admin_client
    app_id = create_application("Avery Bennett", "Submitted", program_id)
    create_application("=BADFORMULA()", "Denied", program_id)

    csv_response = client.get(
        "/administrator/reports.csv",
        params={"report_type": "applicant-status", "status": "Denied"},
    )
    assert csv_response.status_code == 200
    rows = list(csv.reader(io.StringIO(csv_response.text)))
    assert len(rows) == 2
    assert rows[1][0] == "'=BADFORMULA()"
    assert rows[1][4] == "Denied"
    assert "attachment;" in csv_response.headers["content-disposition"]

    record = database.get_application(app_id)
    record["status"] = "In Review"
    database.save_application(record, app_id)

    filtered = client.get(
        "/administrator/reports",
        params={"report_type": "applicant-status", "status": "In Review",
                "generate": "1"},
    )
    assert "Avery Bennett" in filtered.text
    assert "1 record found." in " ".join(filtered.text.split())

def test_advisor_report_table_and_csv_use_the_same_projection(admin_client):
    client, actor, program_id = admin_client
    actor.update(user_type="advisor", assigned_program_ids=[program_id])
    create_application("Advised Applicant", "In Review", program_id)
    other_program = database.save_program({"degree_name": "Another program"})
    create_application("Outside Program", "In Review", other_program)

    params = {"report_type": "custom", "column": ["status", "applicant_name"],
              "program_id": program_id, "generate": "1"}
    page = client.get("/advisor/reports", params=params)
    assert page.status_code == 200, page.text
    table = page.text.split("<table", 1)[1]
    assert table.index("In Review") < table.index("Advised Applicant")
    assert "Outside Program" not in page.text
    assert "Another program" not in page.text
    assert "/advisor/reports.csv?" in page.text

    exported = client.get("/advisor/reports.csv", params=params)
    assert exported.headers["cache-control"] == "no-store"
    rows = list(csv.reader(io.StringIO(exported.text)))
    assert rows[1:] == [["In Review", "Advised Applicant"]]
    denied = client.get("/advisor/reports.csv", params={**params, "program_id": other_program})
    assert denied.status_code in (403, 404)
    assert client.get("/administrator/reports").status_code == 403


def test_program_report_and_chart_views(admin_client):
    client, _, program_id = admin_client
    create_application("Reviewer Queue", "In Review", program_id)
    create_application("Waiting Applicant", "Submitted", program_id, campus="online")
    for kind in ("recommended", "denied-deferred", "in-review", "graphical"):
        response = client.get("/administrator/reports", params={
            "report_type": kind, "program_id": program_id, "generate": "1", "dimension": "campus",
        })
        assert response.status_code == 200, response.text
        assert "Download CSV" in response.text
        if kind == "in-review":
            assert "Reviewer Queue" in response.text
            assert "Waiting Applicant" not in response.text
        if kind == "graphical":
            assert "<meter" in response.text
            assert 'value="1"' in response.text

def test_custom_report_with_all_columns_cleared_keeps_form_open(admin_client):
    client, _, _ = admin_client
    response = client.get("/administrator/reports", params={
        "report_type": "custom", "generate": "1", "select_columns": "1",
    })
    assert response.status_code == 422
    assert "Select at least one column" in response.text
    assert ' checked' not in response.text


def test_program_required_on_current_and_custom_reports(admin_client):
    client, _, _ = admin_client
    for kind in ("current-applicants", "custom"):
        params = {"report_type": kind, "generate": "1"}
        assert client.get("/administrator/reports", params=params).status_code == 422
        assert client.get("/administrator/reports.csv", params=params).status_code == 422
    assert client.get("/administrator/reports.csv", params={
        "report_type": "graphical", "dimension": "ethnicity",
    }).status_code == 422


def test_report_filters_render_native_selects_and_keep_selection(admin_client):
    client, _, program_id = admin_client
    create_application("Test Applicant", "Submitted", program_id, fields={
        "citizenship": "Canadian", "ethnicity": "american_indian", "visa": "F-1",
    })
    response = client.get("/administrator/reports", params={
        "report_type": "custom", "program_id": program_id, "campus": "Main",
        "citizenship": "Canadian", "ethnicity": "american_indian", "generate": "1",
    })
    assert response.status_code == 200, response.text
    for key in ("term", "campus", "status", "decision", "citizenship", "visa",
                "military_affiliation", "ethnicity", "resident_tuition_eligibility"):
        assert f'<select id="filter-{key}" name="{key}"' in response.text
    assert "<datalist" not in response.text
    assert 'value="main" selected>Main</option>' in response.text
    assert 'value="Canadian" selected>Canadian</option>' in response.text
    assert 'value="american_indian" selected>American Indian</option>' in response.text
    assert 'type="search" id="filter-applicant_name"' in response.text
    assert response.text.count('aria-current="page"') == 1
    assert 'id="report-filter-options"' in response.text
    assert "/static/js/pages/admin/reports.js" in response.text


def test_report_options_only_include_advisors_authorized_programs(admin_client):
    client, actor, program_id = admin_client
    other = database.save_program({
        "degree_name": "Outside Program", "terms_offered": ["Outside Term"],
        "campus_offered": ["distance"],
    })
    create_application("Outside Applicant", "Submitted", other, fields={"citizenship": "Outside Citizenship"})
    actor.update(user_type="advisor", assigned_program_ids=[program_id])
    response = client.get("/advisor/reports", params={"report_type": "custom", "program_id": program_id})
    assert response.status_code == 200
    assert "Outside Term" not in response.text
    assert "Outside Citizenship" not in response.text
    assert "Outside Program" not in response.text
