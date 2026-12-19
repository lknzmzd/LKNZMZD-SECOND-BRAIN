"""Regression tests for the additive workspace migration and new API."""
import sqlite3

from fastapi.testclient import TestClient

from second_brain.api import create_app

TOKEN = "test-only-" + "x" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}
NOTES = "/api/v1/notes"


def add(client, **data):
    response = client.post(NOTES, json={"title": "Example", **data}, headers=AUTH)
    assert response.status_code == 201
    return response.json()


def test_v01_migration(tmp_path):
    path = tmp_path / "brain.sqlite3"
    note_id = "12345678-1234-1234-1234-123456789012"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE notes (id TEXT PRIMARY KEY,title TEXT NOT NULL,
            body TEXT NOT NULL,project TEXT NOT NULL,source TEXT NOT NULL,tags TEXT NOT NULL,
            created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
        db.execute("INSERT INTO notes VALUES (?,?,?,?,?,?,?,?)",
                   (note_id,"Old","Private text","Robotics","Book",'["tag"]',"old","old"))
    for _ in range(2):
        with TestClient(create_app(path,TOKEN)) as client:
            response = client.get(NOTES+"/"+note_id,headers=AUTH)
            assert response.status_code == 200
            assert response.json() == {"id":note_id,"title":"Old","body":"Private text",
                "project":"Robotics","source":"Book","tags":["tag"],"created_at":"old",
                "updated_at":"old","kind":"note","favorite":False,"pinned":False}
            assert client.get("/api/v1/activity",headers=AUTH).json() == []


def test_filters_summary_and_activity(tmp_path):
    with TestClient(create_app(tmp_path/"db",TOKEN)) as c:
        idea=add(c,title="Idea",kind="idea",project="A",tags=["Robotics"],pinned=True,favorite=True)
        research=add(c,title="Research",kind="research",project="B",tags=["robotics lab"])
        for params in [{"kind":"idea"},{"pinned":True},{"favorite":True},{"tag":"ROBOTICS"},{"project":"A"}]:
            assert [n["id"] for n in c.get(NOTES,params=params,headers=AUTH).json()] == [idea["id"]]
        assert c.get(NOTES,headers=AUTH).json()[0]["id"]==idea["id"]
        assert c.get("/api/v1/summary",headers=AUTH).json()=={
            "total":2,"favorites":1,"pinned":1,"ideas":1,"research":1,
            "projects":[{"name":"A","count":1},{"name":"B","count":1}]}
        assert c.delete(NOTES+"/"+research["id"],headers=AUTH).status_code==204
        activity=c.get("/api/v1/activity",headers=AUTH).json()
        assert [x["action"] for x in activity]==["deleted","created","created"]
        assert activity[0]["title"] is None and activity[1]["title"] is None
        assert c.get("/api/v1/summary",headers=AUTH).json()["research"]==0


def test_old_update_preserves_metadata_and_stale_write_rejected(tmp_path):
    with TestClient(create_app(tmp_path/"db",TOKEN)) as c:
        note=add(c,kind="research",favorite=True,pinned=True)
        path=NOTES+"/"+note["id"]
        update=c.put(path,json={"title":"Old client"},headers=AUTH).json()
        assert (update["kind"],update["favorite"],update["pinned"])==("research",True,True)
        stale=c.put(path,json={"title":"Stale"},headers={**AUTH,"If-Match":note["updated_at"]})
        assert stale.status_code==409
        assert c.delete(path,headers={**AUTH,"If-Match":note["updated_at"]}).status_code==409
        fresh=c.put(path,json={"title":"Fresh","pinned":False},headers={**AUTH,"If-Match":update["updated_at"]})
        assert fresh.status_code==200 and fresh.json()["pinned"] is False
        assert len(c.get("/api/v1/activity",headers=AUTH).json())==3


def test_workspace_and_security_headers(tmp_path):
    with TestClient(create_app(tmp_path/"db",TOKEN)) as c:
        root=c.get("/")
        assert root.status_code==200 and "Unlock your knowledge." in root.text
        assert root.headers["cache-control"]=="no-store"
        assert "connect-src 'self'" in root.headers["content-security-policy"]
        assert c.get("/assets/workspace.js").status_code==200
        assert c.get("/assets/workspace.css").status_code==200
        for path in ["/api/v1/summary","/api/v1/activity",NOTES]:
            assert c.get(path).status_code==401
            assert c.get(path,headers=AUTH).headers["cache-control"]=="no-store"
        assert c.get(NOTES,params={"kind":"invalid"},headers=AUTH).status_code==422
