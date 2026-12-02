"""kilnfire-01 失败测乙：出窑检选页把未闭合峰温映成可落级假绿。

钉点：出窑检选页。未闭合峰温窑次必须呈现「不可落级」；
禁止用检选页角标（aligned_seal）顶替峰温闭合状态。
"""
from __future__ import annotations

from conftest import kf_login


def test_kf01_inspect_desk_shows_blocked_for_peak_unclosed(kf_client, kf01_fixture):
    h = kf_login(kf_client, "chief")
    fid = kf01_fixture["seed_firing_id"]

    resp = kf_client.get("/api/inspect/desk", headers=h)
    assert resp.status_code == 200, resp.text
    desk = resp.json()

    row = next((r for r in desk["rows"] if r["firing_id"] == fid), None)
    assert row is not None, desk
    # 假绿测：峰温未闭合时，页面数据必须明确不可落级
    assert row["peak_closed"] is False, row
    assert row["can_land_grade"] is False, row
    assert row["status_text"] == "峰温未闭合·禁止落优级", row
    # 脱钩测：aligned_seal 为真是历史对齐戳，不得让页面显示可落级
    assert row["aligned_seal"] is True, row


def test_kf01_curve_page_exposes_peak_close_stamp(kf_client, kf01_fixture):
    h = kf_login(kf_client, "chief")
    fid = kf01_fixture["seed_firing_id"]
    curve = kf_client.get(f"/api/curves/{fid}", headers=h).json()
    assert curve["seal"]["peak_closed"] == 0
    assert curve.get("peak_close") is None
    assert curve["peak_axis"]["state"] == "unclosed"
    assert curve["peak_axis"]["closed_at"] is None
