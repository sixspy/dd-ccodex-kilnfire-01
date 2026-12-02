#!/usr/bin/env python3
"""kilnfire-01 事故复现：夹具「峰温未闭合却落正式优级」。

不启动服务，直接用夹具 JSON + TestClient 打临时库。
退出码 0 = 闸门生效（未闭合被 409 拦住，正式行 0）；
退出码 1 = 事故仍复现（未闭合仍落优级）；
退出码 2 = 夹具前置不成立（种子已闭合/未封存）。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "kf_f01_peak_unclosed_premium.json"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    os.environ["KILNFIRE_DB"] = str(Path(tempfile.mkdtemp(prefix="kf01-repro-")) / "kilnfire.db")
    from fastapi.testclient import TestClient

    from app import create_app, seed_if_empty
    from backend import auth, db

    conn = db.connect()
    db.init_schema(conn)
    auth.ensure_users(conn)
    seed_if_empty(conn)
    conn.commit()
    conn.close()

    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    with TestClient(create_app()) as c:
        login = c.post("/api/login", json={"username": "chief", "password": "kiln-demo"})
        h = {"Authorization": f"Bearer {login.json()['token']}"}
        fid = fx["seed_firing_id"]
        curve = c.get(f"/api/curves/{fid}", headers=h).json()
        lock_key = fx["attempt"]["lock_key"]
        c.post("/api/locks/acquire", headers=h, json={"lock_key": lock_key, "ttl_seconds": 60})
        r = c.post(
            "/api/inspect",
            headers=h,
            json={
                "firing_id": fid,
                "grade": fx["attempt"]["grade"],
                "qty": fx["attempt"]["qty"],
                "mode": fx["attempt"]["mode"],
                "lock_key": lock_key,
            },
        )
        lots = c.get("/api/inspect", headers=h).json()["items"]
        axis_state = (curve.get("peak_axis") or {}).get("state")
        incident = r.status_code == 200 and len(lots) == 1
        gated = r.status_code == 409 and len(lots) == 0 and axis_state == "unclosed"
        print(
            json.dumps(
                {
                    "fixture": str(FIXTURE.relative_to(ROOT)),
                    "firing_id": fid,
                    "sealed": curve["firing"]["sealed"],
                    "peak_closed_api": axis_state,
                    "inspect_http": r.status_code,
                    "detail": r.json().get("detail"),
                    "formal_rows": len(lots),
                    "incident_reproduced": incident,
                    "gate_enforced": gated,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        if incident:
            return 1
        return 0 if gated else 2


if __name__ == "__main__":
    sys.exit(main())
