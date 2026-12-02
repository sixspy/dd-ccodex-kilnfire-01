"""出窑检选：必须对齐已封存窑次。"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend import auth, db
from backend import locks_svc, rules

router = APIRouter(prefix="/api/inspect", tags=["inspect"])

GRADES = {"优等", "合格", "次品", "废品"}
FORMAL_MODE = "formal"
SHADOW_MODE = "shadow"


class InspectIn(BaseModel):
    firing_id: int
    grade: str
    qty: int = Field(gt=0, le=100000)
    note: str = ""
    lock_key: str = locks_svc.PEAK_INSPECT_MUTEX
    mode: str = FORMAL_MODE  # formal | shadow


def _desk_row(firing: dict, seal: dict | None) -> dict:
    """出窑检选页行视图：可落级只看峰温闭合戳，不用 aligned_seal 角标顶替。"""
    peak_closed = bool(seal and seal["peak_closed"])
    if not firing["sealed"]:
        status_text = "曲线未封存·禁止落级"
    elif not peak_closed:
        status_text = "峰温未闭合·禁止落优级"
    else:
        status_text = "峰温轴已闭合·可落级"
    return {
        "firing_id": firing["id"],
        "run_no": firing["run_no"],
        "state": firing["state"],
        "sealed": bool(firing["sealed"]),
        "aligned_seal": bool(seal),
        "peak_closed": peak_closed,
        "peak_c": seal["peak_c"] if seal else None,
        "peak_closed_at": seal.get("peak_closed_at") if seal else None,
        "can_land_grade": bool(firing["sealed"] and peak_closed),
        "status_text": status_text,
    }


@router.get("")
def list_lots(_user=Depends(auth.current_user)):
    conn = db.connect()
    try:
        return {
            "items": db.rows(
                conn,
                """
                SELECT i.*, f.run_no, f.sealed
                FROM inspect_lots i JOIN firings f ON f.id=i.firing_id
                ORDER BY i.id DESC
                """,
            ),
            "shadow": db.rows(conn, "SELECT * FROM shadow_inspect ORDER BY id DESC LIMIT 50"),
        }
    finally:
        conn.close()


@router.get("/desk")
def inspect_desk(_user=Depends(auth.current_user)):
    conn = db.connect()
    try:
        firings = db.rows(conn, "SELECT * FROM firings ORDER BY id")
        seals = {s["firing_id"]: s for s in db.rows(conn, "SELECT * FROM curve_seals")}
        return {"rows": [_desk_row(f, seals.get(f["id"])) for f in firings]}
    finally:
        conn.close()


@router.post("")
def create_lot(body: InspectIn, user=Depends(auth.current_user)):
    if body.grade not in GRADES:
        raise HTTPException(status_code=400, detail="非法等级")
    if body.mode not in {FORMAL_MODE, SHADOW_MODE}:
        raise HTTPException(status_code=400, detail="非法检选模式")
    if body.mode == SHADOW_MODE:
        # 本册锁单一正式写路径（甲）：影子检选匣不作为落地旁门。
        raise HTTPException(status_code=400, detail="本册仅保留正式检选写路径，影子检选匣关闸")
    conn = db.connect()
    try:
        firing = db.one(conn, "SELECT * FROM firings WHERE id=?", (body.firing_id,))
        if not firing:
            raise HTTPException(status_code=404, detail="窑次不存在")
        now = datetime.now(timezone.utc).isoformat()

        # 单一写路径（甲）：峰温闭合校验 + 正式检选落表在同一事务内提交。
        # 校验失败则整笔回滚，正式检选区保持零新增行。
        blocked: str | None = None
        blocked_peak: float | None = None
        with db.transaction(conn):
            locks_svc.require_holder(conn, body.lock_key, user["username"])
            guard = db.one(conn, "SELECT sealed FROM firings WHERE id=?", (body.firing_id,))
            if not guard["sealed"]:
                raise HTTPException(status_code=409, detail="窑次曲线未封存，正式检选禁止落库")
            seal = db.one(conn, "SELECT * FROM curve_seals WHERE firing_id=?", (body.firing_id,))
            if not seal:
                raise HTTPException(status_code=409, detail="缺少封存戳，账实不齐")
            try:
                rules.assert_peak_closed(seal)
            except rules.RuleError as exc:
                # 事务整笔回滚（正式检选区零新增行），拦截痕在回滚后单记。
                blocked, blocked_peak = str(exc), seal["peak_c"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO inspect_lots(firing_id, grade, qty, aligned_seal, created_at, operator, note, peak_closed_at)
                    VALUES (?,?,?,1,?,?,?,?)
                    """,
                    (body.firing_id, body.grade, body.qty, now, user["username"], body.note, seal["peak_closed_at"]),
                )
                lid = cur.lastrowid
                db.audit(conn, user["username"], "inspect.formal", f"lot:{lid}", body.model_dump())
        if blocked is not None:
            with db.transaction(conn):
                db.audit(
                    conn,
                    user["username"],
                    "inspect.blocked_peak_unclosed",
                    f"firing:{body.firing_id}",
                    {**body.model_dump(), "peak_c": blocked_peak},
                )
            raise HTTPException(status_code=409, detail=blocked)
        return db.one(conn, "SELECT * FROM inspect_lots WHERE id=?", (lid,))
    finally:
        conn.close()
