"""验证旅行账单 API 通过的真实所有权检查、分值汇总和持久化。"""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api.main import club_access
from backend.app.api.routes import expenses, trip
from backend.app.club import store as club

BASE = "https://travel.test"
RECORD = {"date": "2027-02-03", "category": "food", "amount_cents": 10001, "note": " 午饭 "}


def client_for(token=None):
    api = FastAPI()
    api.middleware("http")(club_access)
    api.include_router(expenses.router, prefix="/api")
    return TestClient(api, base_url=BASE, headers={"Origin": BASE},
                      cookies={club.COOKIE: token} if token else {})


def path(task="my-trip"):
    return f"/api/trip/status/{task}/expenses"


@pytest.fixture
def account_db(tmp_path, monkeypatch):
    monkeypatch.setattr(club, "ENABLED", True)
    monkeypatch.setattr(club, "ORIGIN", BASE)
    monkeypatch.setattr(club, "DATA", tmp_path)
    monkeypatch.setattr(club, "DB", tmp_path / "club.sqlite3")
    monkeypatch.setattr(trip, "_tasks", {})
    club.initialize()
    with club.connection(write=True) as con:
        for ident, role, token in (("owner", "user", "owner-session"), ("administrator", "admin", "admin-session")):
            con.execute("INSERT INTO users(id,username,password_hash,role,created) VALUES(?,?,?,?,?)",
                        (ident, ident, "not-a-real-hash", role, 1))
            con.execute("INSERT INTO sessions VALUES(?,?,?)", (club.digest(token), ident, club.now()+3600))
        for ident, owner, status in (("my-trip", "owner", "completed"),
                                      ("another-trip", "owner", "completed"),
                                      ("not-finished", "owner", "processing"),
                                      ("admin-trip", "administrator", "completed")):
            payload = json.dumps({"task_id": ident, "status": status})
            con.execute("INSERT INTO trips VALUES(?,?,?,?,?,?,?,?,?,?)", (ident, owner, None, "杭州", "", "", status, payload, 1, 1))


def test_crud_totals_owner_and_cascade(account_db):
    owner = client_for("owner-session")
    outsider = client_for("admin-session")
    assert client_for().get(path()).status_code == 401
    assert owner.get(path()).json() == {"items": [], "total_cents": 0}
    assert owner.get(path("not-finished")).status_code == 404

    first = owner.post(path(), json=RECORD).json()
    ident = first["items"][0]["id"]
    assert first["items"] == [{**RECORD, "note": "午饭", "id": ident}]
    assert first["total_cents"] == 10001
    assert outsider.get(path()).status_code == 404
    assert outsider.post(path(), json=RECORD).status_code == 404
    assert outsider.put(f"{path()}/{ident}", json=RECORD).status_code == 404
    assert outsider.delete(f"{path()}/{ident}").status_code == 404
    assert owner.delete(f"{path('another-trip')}/{ident}").status_code == 404
    assert owner.get(path("admin-trip")).status_code == 404

    another = owner.post(path(), json={**RECORD, "date": "2027-02-05", "amount_cents": 19}).json()
    assert another["total_cents"] == 10020
    assert another["items"][0]["date"] == "2027-02-05"
    assert client_for("owner-session").get(path()).json() == another

    update = owner.put(f"{path()}/{ident}", json={**RECORD, "amount_cents": 83, "category": "transport"}).json()
    assert update["total_cents"] == 102
    assert update["items"][1]["category"] == "transport"
    after = owner.delete(f"{path()}/{ident}").json()
    assert after["total_cents"] == 19 and len(after["items"]) == 1

    with club.connection(write=True) as con:
        con.execute("DELETE FROM trips WHERE id=?", ("my-trip",))
        assert con.execute("SELECT COUNT(*) FROM trip_expenses").fetchone()[0] == 0
    assert owner.get(path()).status_code == 404


@pytest.mark.parametrize("override", [
    {"date": "2027-02-30"}, {"date": "20270203"}, {"amount_cents": 1.2}, {"amount_cents": "19"},
    {"amount_cents": True}, {"amount_cents": 0}, {"amount_cents": 100_000_000}, {"category": "anything"},
    {"note": "a" * 121}, {"currency": "US"},
])
def test_invalid_entries_never_write(override, account_db):
    owner = client_for("owner-session")
    assert owner.post(path(), json={**RECORD, **override}).status_code == 422
    assert owner.get(path()).json() == {"items": [], "total_cents": 0}


def test_local_task_database_is_isolated_and_persists(tmp_path, monkeypatch):
    monkeypatch.setattr(club, "ENABLED", False)
    monkeypatch.setattr(trip, "_TASKS_DATA_DIR", tmp_path)
    monkeypatch.setattr(trip, "_tasks", {"my-trip": {"status": "completed"}})
    local = client_for()
    assert local.get(path()).json() == {"items": [], "total_cents": 0}
    assert not (tmp_path / "expenses.sqlite3").exists()
    assert local.post(path("not-here"), json=RECORD).status_code == 404
    created = local.post(path(), json=RECORD).json()
    db = tmp_path / "expenses.sqlite3"
    assert db.stat().st_mode & 0o777 == 0o600
    assert client_for().get(path()).json() == created
