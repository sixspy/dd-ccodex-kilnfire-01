"""窑次写口争用锁。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend import auth, db

router = APIRouter(prefix="/api/locks", tags=["locks"])


class AcquireIn(BaseModel):
    lock_key: str
    ttl_seconds: int = 120


@router.get("")
def list_locks(_user=Depends(auth.current_user)):
    conn = db.connect()
    try:
        return {
            "holders": db.rows(conn, "SELECT * FROM lock_holders"),
            "traces": db.rows(conn, "SELECT * FROM contention_traces ORDER BY id DESC LIMIT 50"),
        }
    finally:
        conn.close()


@router.post("/acquire")
def acquire(body: AcquireIn, user=Depends(auth.current_user)):
    conn = db.connect()
    try:
        now = datetime.now(timezone.utc)
        expires = (now + timedelta(seconds=body.ttl_seconds)).isoformat()
        with db.transaction(conn):
            # 单条原子 CAS：仅当键位空缺、已过期、或同一持锁人时才占位成功。
            # 两路并发抢同一键时 SQLite 写锁串行化，落败方 changes()==0。
            conn.execute(
                """
                INSERT INTO lock_holders(lock_key, holder, generation, expires_at)
                VALUES (?,?,1,?)
                ON CONFLICT(lock_key) DO UPDATE SET holder=excluded.holder,
                  generation=lock_holders.generation + 1, expires_at=excluded.expires_at
                WHERE lock_holders.holder = excluded.holder
                   OR lock_holders.expires_at IS NULL
                   OR lock_holders.expires_at <= ?
                """,
                (body.lock_key, user["username"], expires, now.isoformat()),
            )
            won = conn.execute("SELECT changes() AS c").fetchone()["c"] == 1
            conn.execute(
                "INSERT INTO contention_traces(lock_key, actor, result, created_at) VALUES (?,?,?,?)",
                (body.lock_key, user["username"], "won" if won else "lost", now.isoformat()),
            )
            holder = db.one(conn, "SELECT * FROM lock_holders WHERE lock_key=?", (body.lock_key,))
        if not won:
            # 落败方只留争用痕；锁位仍归胜方，正式检选位不因落败请求而写第二笔。
            raise HTTPException(status_code=409, detail="锁被占用")
        return {
            "lock_key": body.lock_key,
            "holder": user["username"],
            "generation": holder["generation"],
            "expires_at": expires,
        }
    finally:
        conn.close()


@router.post("/release")
def release(lock_key: str, user=Depends(auth.current_user)):
    conn = db.connect()
    try:
        with db.transaction(conn):
            holder = db.one(conn, "SELECT * FROM lock_holders WHERE lock_key=?", (lock_key,))
            if not holder:
                return {"ok": True}
            if holder["holder"] != user["username"]:
                raise HTTPException(status_code=403, detail="非持锁人")
            conn.execute("DELETE FROM lock_holders WHERE lock_key=?", (lock_key,))
        return {"ok": True}
    finally:
        conn.close()


PEAK_INSPECT_MUTEX = "峰温检选互斥"


def require_holder(conn, lock_key: str, username: str) -> dict:
    holder = db.one(conn, "SELECT * FROM lock_holders WHERE lock_key=?", (lock_key,))
    if not holder or holder["holder"] != username:
        raise HTTPException(status_code=409, detail="未持锁不得写正式")
    exp = holder.get("expires_at")
    if exp:
        from datetime import datetime, timezone

        if datetime.fromisoformat(exp) <= datetime.now(timezone.utc):
            raise HTTPException(status_code=409, detail="锁已过期，未持锁不得写正式")
    return holder
