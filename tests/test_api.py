from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from second_brain.api import create_app

TOKEN = "test-only-" + "x" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
NOTES = "/api/v1/notes"


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "brain.sqlite3", TOKEN)) as c:
        yield c


def add(client, **data):
    response = client.post(NOTES, json={"title": "Example", **data}, headers=AUTH)
    assert response.status_code == 201
    return response.json()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "version": "0.2.0"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic wrong"}])
def test_authentication(client, headers):
    assert client.get(NOTES, headers=headers).status_code == 401
    assert client.post(NOTES, json={"title": "Denied"}, headers=headers).status_code == 401


def test_fail_closed(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(tmp_path / "db", "")


def test_lifecycle(client):
    note = add(client, title="Design decision", body="Keep data local", tags=["privacy"])
    url = f"{NOTES}/{note['id']}"
    assert client.get(url, headers=AUTH).json() == note
    assert client.put(url, json={"title": "New title"}, headers=AUTH).status_code == 200
    updated = client.get(url, headers=AUTH).json()
    assert updated["title"] == "New title"
    assert updated["created_at"] == note["created_at"]
    assert updated["body"] == ""
    assert client.delete(url, headers=AUTH).status_code == 204
    assert client.get(url, headers=AUTH).status_code == 404
    assert client.delete(url, headers=AUTH).status_code == 404


def test_search_and_project(client):
    note = add(client, title="Überprüfung", project="JARVIS", tags=["hardware"], source="manual")
    add(client, title="Other", project="NEXUS")
    for term in ["ÜBER", "hardware", "manual"]:
        result = client.get(NOTES, params={"q": term, "project": "JARVIS"}, headers=AUTH).json()
        assert [x["id"] for x in result] == [note["id"]]


def test_literal_search(client):
    note = add(client, title="100% complete")
    add(client, title="Nothing")
    assert [x["id"] for x in client.get(NOTES, params={"q": "%"}, headers=AUTH).json()] == [note["id"]]
    assert client.get(NOTES, params={"q": "' OR 1=1 --"}, headers=AUTH).json() == []


def test_pagination(client):
    for i in range(3):
        add(client, title=f"Note {i}")
    first = client.get(NOTES, params={"limit": 2}, headers=AUTH).json()
    second = client.get(NOTES, params={"limit": 2, "offset": 2}, headers=AUTH).json()
    assert len(first) == 2 and len(second) == 1
    assert len({x["id"] for x in first + second}) == 3


@pytest.mark.parametrize("payload", [{"title": " "}, {"title": "x"*241},
    {"title": "ok", "tags": [""]}, {"title": "ok", "unknown": 1}])
def test_invalid_input(client, payload):
    assert client.post(NOTES, json=payload, headers=AUTH).status_code == 422


def test_invalid_id_and_limit(client):
    assert client.get(NOTES + "/invalid", headers=AUTH).status_code == 422
    assert client.get(NOTES, params={"limit": 101}, headers=AUTH).status_code == 422
    assert client.put(f"{NOTES}/{uuid4()}", json={"title": "missing"}, headers=AUTH).status_code == 404


def test_persistence(tmp_path):
    path = tmp_path / "brain.sqlite3"
    with TestClient(create_app(path, TOKEN)) as c:
        note = add(c)
    with TestClient(create_app(path, TOKEN)) as c:
        assert c.get(f"{NOTES}/{note['id']}", headers=AUTH).json() == note


def test_all_mutations_require_auth(client):
    note = add(client)
    url = f"{NOTES}/{note['id']}"
    assert client.get(url).status_code == 401
    assert client.put(url, json={"title": "Denied"}).status_code == 401
    assert client.delete(url).status_code == 401
    assert client.get(url, headers=AUTH).json() == note
