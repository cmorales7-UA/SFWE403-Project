"""SRS 9.2.8: letters are stored with the application and hidden from applicants."""
import re

import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.clients import database
from backend.service import mailer
from backend.tests.test_applications import create, login, register, setup


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GDAS_DB_PATH", str(tmp_path / "gdas-test.sqlite3"))
    with TestClient(app) as browser:
        yield browser


def reference_credentials(client, monkeypatch, application_id):
    """Advisor requests a letter; return the emailed login name and code."""
    delivered = []
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, body: delivered.append(body))
    login(client, "advisor")
    assert client.post(
        f"/api/applications/{application_id}/preliminary-review",
        json={"review_comments": "", "missing_information": ""},
    ).status_code == 200
    assert client.post(
        f"/api/applications/{application_id}/recommendation-requests",
        json={"reference_number": 1},
    ).status_code == 200
    body = delivered[-1]
    return (
        re.search(r"login name: (\S+)", body).group(1),
        re.search(r"Authorization code: (\S+)", body).group(1),
    )


def submit(client, login_name, code, **extra):
    data = {"login_name": login_name, "authorization_code": code,
            "submission_method": "typed", "recommendation_text": "Excellent student."}
    data.update(extra.pop("data", {}))
    return client.post("/api/recommendations", data=data, **extra)


def test_reference_submits_once_and_credentials_are_checked(client, monkeypatch):
    _, _, _, _, degree_id = setup(client)
    application_id = create(client, degree_id)
    name, code = reference_credentials(client, monkeypatch, application_id)

    client.cookies.clear()  # references have no session
    assert submit(client, name, "wrong-code").status_code == 401
    assert submit(client, "ref_unknown", code).status_code == 401
    assert submit(client, name, code, data={"recommendation_text": "  "}).status_code == 422

    assert submit(client, name, code).status_code == 201
    assert submit(client, name, code).status_code == 409


def test_letters_are_confidential_and_scoped(client, monkeypatch):
    _, _, _, _, degree_id = setup(client)
    application_id = create(client, degree_id)
    name, code = reference_credentials(client, monkeypatch, application_id)
    assert submit(client, name, code).status_code == 201
    url = f"/api/applications/{application_id}/recommendation-letters"

    login(client, "student")  # the applicant never sees letters
    assert client.get(url).status_code == 403

    login(client, "other")
    assert client.get(url).status_code == 403

    login(client, "advisor")
    letters = client.get(url).json()
    assert len(letters) == 1
    assert letters[0]["application_id"] == application_id
    assert letters[0]["body"] == "Excellent student."

    login(client, "admin")
    assert len(client.get(url).json()) == 1
    assert client.patch("/api/users/4", json={"assigned_program_ids": []}).status_code == 200

    login(client, "advisor")  # advisor no longer assigned to the program
    assert client.get(url).status_code == 403


def test_uploaded_file_validation_and_download(client, monkeypatch):
    _, _, _, _, degree_id = setup(client)
    application_id = create(client, degree_id)
    name, code = reference_credentials(client, monkeypatch, application_id)
    client.cookies.clear()

    def upload(filename, content):
        return submit(
            client, name, code,
            data={"submission_method": "upload", "recommendation_text": ""},
            files={"recommendation_file": (filename, content, "application/octet-stream")},
        )

    assert upload("letter.txt", b"%PDF-1.4").status_code == 422
    assert upload("letter.pdf", b"not really a pdf").status_code == 422
    assert upload("letter.pdf", b"x" * (5 * 1024 * 1024 + 1)).status_code in {413, 422}
    assert upload("../../evil.pdf", b"%PDF-1.4 content").status_code == 201

    login(client, "admin")
    url = f"/api/applications/{application_id}/recommendation-letters"
    letter = client.get(url).json()[0]
    assert letter["filename"] == "evil.pdf"  # path parts are stripped
    assert "content" not in letter
    download = client.get(f"{url}/{letter['id']}/file")
    assert download.status_code == 200
    assert download.content == b"%PDF-1.4 content"

    login(client, "student")
    assert client.get(f"{url}/{letter['id']}/file").status_code == 403
