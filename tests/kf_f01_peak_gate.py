"""kilnfire-01 失败测甲：峰温未闭合仍插入 formal 检选级。

钉点：落库路径。峰温闭合校验与正式检选落表必须同一数据库事务提交；
校验失败时正式检选区保持零新增行。
"""
from __future__ import annotations

import os
import sqlite3

from conftest import kf_acquire, kf_login


def _direct_rows(sql: str, args: tuple = ()) -> list[tuple]:
    """绕过业务接口直读库卷：证明正式检选区物理零新增行。"""
    conn = sqlite3.connect(os.environ["KILNFIRE_DB"])
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def test_kf01_peak_unclosed_formal_inspect_inserts_zero_rows(kf_client, kf01_fixture):
    h = kf_login(kf_client, "chief")
    fid = kf01_fixture["seed_firing_id"]
    attempt = kf01_fixture["attempt"]

    # 前置：曲线已封存（seal 戳在），但峰温轴未闭合
    curve = kf_client.get(f"/api/curves/{fid}", headers=h).json()
    assert curve["firing"]["sealed"] == 1
    assert curve["seal"] is not None
    peak_closed = curve.get("peak_close") or curve["seal"].get("peak_closed")
    assert not peak_closed, "夹具前置应保持峰温未闭合"
    assert _direct_rows("SELECT COUNT(*) FROM inspect_lots")[0][0] == 0

    lock = kf_acquire(kf_client, h, attempt["lock_key"])
    assert lock.status_code == 200, lock.text

    # 事故复现：峰温未闭合，却尝试落正式优级章
    body = {
        "firing_id": fid,
        "grade": attempt["grade"],
        "qty": attempt["qty"],
        "mode": attempt["mode"],
        "lock_key": attempt["lock_key"],
    }
    r = kf_client.post("/api/inspect", headers=h, json=body)

    # 失败测甲：不得落库，且正式检选区物理零新增行
    assert r.status_code == 409, r.text
    assert kf01_fixture["expected_after_fix"]["blocked_reason_contains"] in r.json()["detail"]
    assert _direct_rows("SELECT COUNT(*) FROM inspect_lots")[0][0] == 0
    assert kf_client.get("/api/inspect", headers=h).json()["items"] == []

    # 拦截痕单记一笔，便于审计追查（不写正式检选表）
    actions = [a for (a,) in _direct_rows("SELECT action FROM audit_events")]
    assert "inspect.blocked_peak_unclosed" in actions, actions


def test_kf01_peak_close_stamp_is_atomic_with_seal(kf_client, kf01_fixture):
    """闭合戳落表后，正式优级方可落；闭合前同一窑次零新增行。"""
    h = kf_login(kf_client, "chief")
    fid = kf01_fixture["seed_firing_id"]
    key = kf01_fixture["attempt"]["lock_key"]

    kf_acquire(kf_client, h, key)
    blocked = kf_client.post(
        "/api/inspect", headers=h, json={"firing_id": fid, "grade": "优等", "qty": 4, "mode": "formal", "lock_key": key}
    )
    assert blocked.status_code == 409
    assert _direct_rows("SELECT COUNT(*) FROM inspect_lots WHERE firing_id=?", (fid,))[0][0] == 0

    kf_acquire(kf_client, h, "curve-seal")
    close = kf_client.post(f"/api/curves/{fid}/peak-close", headers=h, json={"lock_key": "curve-seal"})
    assert close.status_code == 200, close.text
    assert close.json()["closed_by"] == "chief"

    ok = kf_client.post(
        "/api/inspect", headers=h, json={"firing_id": fid, "grade": "优等", "qty": 4, "mode": "formal", "lock_key": key}
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["peak_closed_at"] is not None
    assert _direct_rows("SELECT COUNT(*) FROM inspect_lots WHERE firing_id=?", (fid,))[0][0] == 1


def test_kf01_peak_unclosed_does_not_contaminate_other_firings(kf_client, kf01_fixture):
    """峰温未闭合仅拦截目标窑次；已闭合峰温的窑次不受连坐。"""
    h = kf_login(kf_client, "chief")
    fid = kf01_fixture["seed_firing_id"]
    attempt = kf01_fixture["attempt"]

    # 新建窑次并完整封存 + 闭合峰温轴
    body = {
        "kiln_id": 1,
        "cart_id": 3,
        "glaze_batch_id": 1,
        "run_no": "F-KF01-CLOSED",
        "target_peak_c": 1200,
    }
    new_id = kf_client.post("/api/firings", headers=h, json=body).json()["id"]
    for minute, temp in [(0, 25), (60, 500), (180, 1180)]:
        kf_client.post(f"/api/curves/{new_id}/points", headers=h, json={"minute_offset": minute, "temp_c": temp})
    kf_acquire(kf_client, h, "curve-seal")
    seal = kf_client.post(f"/api/curves/{new_id}/seal", headers=h, json={"lock_key": "curve-seal"})
    assert seal.status_code == 200, seal.text
    close = kf_client.post(f"/api/curves/{new_id}/peak-close", headers=h, json={"lock_key": "curve-seal"})
    assert close.status_code == 200, close.text

    kf_acquire(kf_client, h, attempt["lock_key"])
    ok = kf_client.post(
        "/api/inspect",
        headers=h,
        json={"firing_id": new_id, "grade": "优等", "qty": 3, "mode": "formal", "lock_key": attempt["lock_key"]},
    )
    assert ok.status_code == 200, ok.text

    # 目标窑次仍未闭合，正式落库仍须拒绝
    bad = kf_client.post(
        "/api/inspect",
        headers=h,
        json={"firing_id": fid, "grade": "优等", "qty": 7, "mode": "formal", "lock_key": attempt["lock_key"]},
    )
    assert bad.status_code == 409, bad.text
    items = kf_client.get("/api/inspect", headers=h).json()["items"]
    assert len(items) == 1
    assert items[0]["firing_id"] == new_id
