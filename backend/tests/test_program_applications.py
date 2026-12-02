"""SRS 9.2.6 and 9.2.7: per-program retrieval and filtering."""
import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.tests.test_applications import create, login, register, setup


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GDAS_DB_PATH", str(tmp_path / "gdas-test.sqlite3"))
    with TestClient(app) as browser:
        yield browser


def two_applications(client):
    _, _, _, _, degree_id = setup(client)
    first = create(client, degree_id)  # submitted, full_name "Student Student"
    register(client, "student2")
    login(client, "student2")
    response = client.post("/api/applications", json={
        "program_id": degree_id, "campus": "main", "term": "Fall 2027",
        "fields": {"full_name": "Zed Person", "reference_1_name": "Dr. Z",
                   "reference_1_contact": "z@example.test"},
        "submitted": False,
    })
    assert response.status_code == 201, response.text
    return degree_id, first, response.json()["id"]


def test_roles_and_program_scope(client):
    degree_id, first, second = two_applications(client)
    url = f"/api/programs/{degree_id}/applications"

    login(client, "admin")
    assert {a["id"] for a in client.get(url).json()} == {first, second}
    assert client.get("/api/programs/9999/applications").status_code == 404

    login(client, "advisor")
    assert len(client.get(url).json()) == 2

    login(client, "student")
    assert client.get(url).status_code == 403

    login(client, "other", "reviewer")  # reviewer with no assignments sees nothing
    assert client.get(url).json() == []
    assert client.get(url + "?campus=main").status_code == 403

    login(client, "admin")
    assert client.patch("/api/users/4", json={"assigned_program_ids": []}).status_code == 200
    login(client, "advisor")
    assert client.get(url).status_code == 403


def test_filtering_on_application_fields(client):
    degree_id, first, second = two_applications(client)
    url = f"/api/programs/{degree_id}/applications"
    login(client, "advisor")

    everything = client.get(url).json()
    second_status = next(a for a in everything if a["id"] == second)["status"]
    first_status = next(a for a in everything if a["id"] == first)["status"]
    assert first_status != second_status

    by_name = client.get(url, params={"full_name": "student2 student"}).json()
    assert [a["id"] for a in by_name] == [second]

    by_reference = client.get(url, params={"reference_1_name": "dr. z"}).json()
    assert [a["id"] for a in by_reference] == [second]

    by_status = client.get(url, params={"status": second_status}).json()
    assert [a["id"] for a in by_status] == [second]

    both = client.get(url, params={"campus": "MAIN", "status": first_status}).json()
    assert [a["id"] for a in both] == [first]

    assert client.get(url, params={"full_name": "nobody"}).json() == []
    assert client.get(url, params={"no_such_field": "x"}).status_code == 422
