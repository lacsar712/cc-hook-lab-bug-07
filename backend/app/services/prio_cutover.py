"""重试调度忽略优先级切流账册：锁指纹、拒回刷，调度改读带优先级的读集合。"""
from __future__ import annotations

import hashlib

from app.db import 连接
from app.services import prio as core
from app.services.入队 import _迁移待重试列

_SLUG = "prio"
_TITLE = "重试调度忽略优先级"
_OK = "调度已亮"


def _指纹(conn) -> str:
    """对当前带优先级的调度序取指纹：读集合变了指纹就变，回刷旧序对不上。"""
    rows = conn.execute(
        "SELECT r.事件号, r.优先级, r.入队时 FROM 待重试 r "
        "JOIN 事件 e ON e.事件号 = r.事件号 "
        "WHERE e.状态 IN ('待投','投递中') "
        "ORDER BY CASE r.优先级 WHEN '紧急' THEN 0 WHEN '高' THEN 1 "
        "WHEN '普通' THEN 2 WHEN '低' THEN 3 ELSE 2 END, r.入队时, r.事件号"
    ).fetchall()
    raw = "|".join(f"{r['事件号']}:{r['优先级']}:{r['入队时']}" for r in rows)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def 锁指纹切流(note: str = "") -> dict:
    conn = 连接()
    try:
        core._ensure(conn)
        _迁移待重试列(conn)
        fp = _指纹(conn)
        core._set(conn, f"{_SLUG}_cutover_fp", fp)
        core._set(conn, f"{_SLUG}_active_read", core._CUTOVER)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        core._set(conn, f"{_SLUG}_panel_chip", _OK)
        core._set(conn, f"{_SLUG}_truth", _OK)
        core._set(conn, f"{_SLUG}_cutover_note", note or _TITLE)
        conn.commit()
    finally:
        conn.close()
    return {
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
    }


def append_cutover(ref_id: int, note: str = "") -> dict:
    conn = 连接()
    try:
        core._ensure(conn)
        core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", note or _TITLE)
        conn.commit()
    finally:
        conn.close()
    return {
        "ref_id": ref_id,
        "note": note,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
    }


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    return dash
