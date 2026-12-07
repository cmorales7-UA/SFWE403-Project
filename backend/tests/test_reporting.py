from hashlib import sha256

import pytest
from fastapi import HTTPException

from backend.clients import database
from backend.service import graduate_college
from backend.service.reporting import DIMENSIONS, report


@pytest.fixture
def cases(monkeypatch, tmp_path):
    monkeypatch.setenv("GDAS_DB_PATH", str(tmp_path / "report.sqlite3"))
    prompt = "Which lab interests you?"
    key = "program_question_" + sha256(prompt.casefold().encode()).hexdigest()[:12]
    program = database.save_program({"degree_name": "Computing", "degree_level": "masters",
                                     "custom_questions": [prompt], "application_fee": 75})
    other = database.save_program({"degree_name": "Physics"})
    advisor = {"id": 9, "user_type": "advisor", "assigned_program_ids": [program]}

    def add(name, status, decision="", degree=program):
        app_id = database.save_application({
            "owner_id": 1, "program_id": degree, "status": status, "term": "Fall",
            "applicant_name": name, "campus": "online", "fields": {
                key: "Optics", "preferred_pronoun": "they", "citizenship": "Canadian",
                "university_name": "University of Arizona", "degree_received_date": "2020-04-03",
                "reference_3_contact": "third@example.test", "authorization_code": "private",
            },
        })
        if decision:
            with database.connect() as db:
                graduate_college.ensure_tables(db)
                db.execute("""INSERT INTO graduate_college_decisions
                           (application_id, advisor_id, decision, rationale)
                           VALUES (?, 9, ?, 'review')""", (app_id, decision))
        return app_id

    add("Draft", "In Process")
    add("Pending", "In Review", "Recommend")
    add("Deferred", "In Review", "Defer")
    add("Declined", "Denied", "Deny")
    add("Enrolled", "Intent to Matriculate", "Recommend")
    add("Other", "In Review", degree=other)
    return advisor, program, other


@pytest.mark.parametrize(("kind", "names"), [
    ("current-applicants", {"Pending", "Deferred"}),
    ("recommended", {"Pending", "Enrolled"}),
    ("denied-deferred", {"Deferred", "Declined"}),
    ("in-review", {"Pending", "Deferred"}),
])
def test_program_reports(cases, kind, names):
    advisor, program, _ = cases
    result = report(advisor, kind, program)
    assert {r["applicant_name"] for r in result["rows"]} == names
    assert all(r["citizenship"] == "Canadian" for r in result["rows"])
    assert all("authorization_code" not in r for r in result["rows"])


def test_select_columns_filter_and_read_saved_answers(cases):
    actor, program, _ = cases
    fields = ["applicant_name", "supplemental_responses", "reference_3_contact", "application_fee", "payment"]
    result = report(actor, "custom", program, fields, {
        "decision": "Intent to Matriculate", "supplemental_responses": "optics", "citizenship": "canadian",
    })
    assert result["columns"] == fields
    assert result["rows"] == [dict(zip(fields, [
        "Enrolled", "Which lab interests you?: Optics", "third@example.test", "75", "",
    ]))]


def test_charts_and_program_access(cases):
    actor, program, other = cases
    for dim in DIMENSIONS:
        result = report(actor, "graphical", program, dimension=dim)
        assert sum(result["chart"].values()) == 3
    assert report(actor, "graphical", program, dimension="prior_ua_degree")["chart"] == {"Yes": 3}
    assert report(actor, "graphical", program, dimension="gender")["chart"] == {"Not recorded": 3}
    with pytest.raises(HTTPException) as err:
        report(actor, "custom", other)
    assert err.value.status_code == 404
    with pytest.raises(HTTPException) as err:
        report({"user_type": "applicant"}, "graphical", program)
    assert err.value.status_code == 403
    with pytest.raises(HTTPException) as err:
        report(actor, "custom", program, ["authorization_code"])
    assert err.value.status_code == 422


def test_recommendation_receipts_do_not_expose_letter_content(cases):
    actor, program, _ = cases
    app_id = next(app["id"] for app in database.applications()
                  if app["applicant_name"] == "Pending")
    with database.connect() as db:
        db.execute(
            """INSERT INTO recommendation_letters
               (application_id, request_id, reference_number, reference_name, method, body)
               VALUES (?, 999, 1, 'Professor Example', 'typed', 'Confidential letter body')""",
            (app_id,),
        )
    result = report(actor, "current-applicants", program)
    row = next(row for row in result["rows"] if row["applicant_name"] == "Pending")
    assert "Professor Example" in row["recommendation_receipts"]
    assert "Confidential letter body" not in str(row)
