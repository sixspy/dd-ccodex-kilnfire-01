"""kilnfire-01 争用失败测：两路抢「峰温检选互斥」无锁双成。

钉点：占位键「峰温检选互斥」。落败方只记检选争用痕，
正式检选位禁写第二笔。
"""
from __future__ import annotations

import threading

from conftest import kf_acquire, kf_login

RACE_KEY = "峰温检选互斥"


def _race_acquire(client, headers, key, barrier, results):
    barrier.wait()
    r = client.post("/api/locks/acquire", headers=headers, json={"lock_key": key, "ttl_seconds": 120})
    results.append((headers["Authorization"], r.status_code, r.json() if r.status_code < 500 else r.text))


def test_kf01_mutex_double_wins_under_race(kf_client):
    ha = kf_login(kf_client, "chief")
    hb = kf_login(kf_client, "inspector")
    rounds = 12
    for round_no in range(rounds):
        barrier = threading.Barrier(2)
        results = []
        threads = [
            threading.Thread(target=_race_acquire, args=(kf_client, ha, RACE_KEY, barrier, results)),
            threading.Thread(target=_race_acquire, args=(kf_client, hb, RACE_KEY, barrier, results)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        codes = sorted(r[1] for r in results)
        assert codes == [200, 409], (round_no, results)

        # 每轮清键，复跑下一轮；清键本身也必须守恒
        for h in (ha, hb):
            kf_client.post(f"/api/locks/release?lock_key={RACE_KEY}", headers=h)

    locks = kf_client.get("/api/locks", headers=ha).json()
    lost = [t for t in locks["traces"] if t["lock_key"] == RACE_KEY and t["result"] == "lost"]
    won = [t for t in locks["traces"] if t["lock_key"] == RACE_KEY and t["result"] == "won"]
    assert len(won) == rounds, locks
    assert len(lost) == rounds, locks


def test_kf01_loser_cannot_write_second_formal_lot(kf_client, kf01_fixture):
    """落败方只记争用痕；正式检选位禁写第二笔。"""
    fid = kf01_fixture["seed_firing_id"]
    winner = kf_login(kf_client, "chief")
    loser = kf_login(kf_client, "inspector")

    # 先闭合峰温轴，确保拒绝原因只来自互斥键，而非峰温闸
    kf_acquire(kf_client, winner, "curve-seal")
    close = kf_client.post(f"/api/curves/{fid}/peak-close", headers=winner, json={"lock_key": "curve-seal"})
    assert close.status_code == 200, close.text

    win = kf_acquire(kf_client, winner, RACE_KEY)
    assert win.status_code == 200, win.text
    lose = kf_acquire(kf_client, loser, RACE_KEY)
    assert lose.status_code == 409, lose.text

    ok = kf_client.post(
        "/api/inspect",
        headers=winner,
        json={"firing_id": fid, "grade": "合格", "qty": 2, "mode": "formal", "lock_key": RACE_KEY},
    )
    assert ok.status_code == 200, ok.text

    second = kf_client.post(
        "/api/inspect",
        headers=loser,
        json={"firing_id": fid, "grade": "优等", "qty": 5, "mode": "formal", "lock_key": RACE_KEY},
    )
    assert second.status_code == 409, second.text

    items = kf_client.get("/api/inspect", headers=winner).json()["items"]
    assert len(items) == 1, items
    traces = kf_client.get("/api/locks", headers=winner).json()["traces"]
    assert any(t["actor"] == "inspector" and t["result"] == "lost" for t in traces), traces
