#!/usr/bin/env python3
"""并发双请求脚本 race_kf_f01_peak：两路抢「峰温检选互斥」。

用法（在临时库启动 services）：
  KILNFIRE_DB=/tmp/x.db uvicorn app:app --port 12641 &
  PYTHONPATH=/workspace .venv/bin/python /tmp/kfrepro/race_kf_f01_peak.py --base http://127.0.0.1:12641
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time

import httpx

RACE_KEY = "峰温检选互斥"


def login(base: str, user: str) -> dict:
    r = httpx.post(f"{base}/api/login", json={"username": user, "password": "kiln-demo"})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:12640")
    ap.add_argument("--firing-id", type=int, default=1)
    args = ap.parse_args()
    base = args.base.rstrip("/")

    ha, hb = login(base, "chief"), login(base, "inspector")
    barrier = threading.Barrier(2)
    results: list[tuple[str, int, dict]] = []

    def grab(name, h):
        barrier.wait()
        r = httpx.post(f"{base}/api/locks/acquire", headers=h, json={"lock_key": RACE_KEY, "ttl_seconds": 120})
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text}
        results.append((name, r.status_code, body))

    threads = [threading.Thread(target=grab, args=(n, h)) for n, h in (("chief", ha), ("inspector", hb))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    wins = [r for r in results if r[1] == 200]
    losses = [r for r in results if r[1] == 409]
    report = {
        "race_key": RACE_KEY,
        "results": [{"actor": n, "status": s} for n, s, _ in results],
        "double_wins": len(wins) > 1,
        "winner": wins[0][0] if wins else None,
        "loser": losses[0][0] if losses else None,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if (len(wins) == 1 and len(losses) == 1) else 1


if __name__ == "__main__":
    sys.exit(main())
