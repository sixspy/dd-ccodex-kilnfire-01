"""kilnfire-01 共享夹具。

夹具「峰温未闭合却落正式优级」：种子窑次已封存曲线，但峰温轴尚未闭合，
出窑检选却尝试登记正式优级章。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
KF01_FIXTURE = ROOT / "fixtures" / "kf_f01_peak_unclosed_premium.json"


def load_kf01_fixture() -> dict:
    return json.loads(KF01_FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture()
def kf01_fixture() -> dict:
    return load_kf01_fixture()


@pytest.fixture()
def kf_client(tmp_path, monkeypatch):
    dbfile = tmp_path / "kilnfire_kf01.db"
    monkeypatch.setenv("KILNFIRE_DB", str(dbfile))

    from backend import auth, db
    from app import create_app, seed_if_empty

    conn = db.connect()
    db.init_schema(conn)
    auth.ensure_users(conn)
    seed_if_empty(conn)
    conn.commit()
    conn.close()

    application = create_app()
    with TestClient(application) as c:
        yield c


def kf_login(client: TestClient, username: str = "chief") -> dict:
    r = client.post("/api/login", json={"username": username, "password": "kiln-demo"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def kf_acquire(client: TestClient, headers: dict, key: str, ttl: int = 120) -> object:
    return client.post("/api/locks/acquire", headers=headers, json={"lock_key": key, "ttl_seconds": ttl})


def kf_close_peak(client: TestClient, headers: dict, firing_id: int, lock_key: str = "curve-seal") -> object:
    """先拿封存锁（幂等：已被同一人持有时 409 亦可），再闭合峰温轴。"""
    kf_acquire(client, headers, lock_key)
    return client.post(
        f"/api/curves/{firing_id}/peak-close",
        headers=headers,
        json={"lock_key": lock_key},
    )
