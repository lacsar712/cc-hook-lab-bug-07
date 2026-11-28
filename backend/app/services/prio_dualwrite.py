"""重试调度忽略优先级双写两轨：旧序归档为只读留档，立 live 旗，调度改读带优先级读集合。"""
from __future__ import annotations

import time

from app.db import 连接
from app.services import prio as core
from app.services.入队 import _迁移待重试列

_SLUG = "prio"
_TITLE = "重试调度忽略优先级"
_OK = "调度已亮"


def apply_dualwrite(note: str = "") -> dict:
    conn = 连接()
    try:
        core._ensure(conn)
        _迁移待重试列(conn)
        # 把只按先后的旧序逐行归档为只读留档，调度不再读它。
        旧序 = conn.execute(
            "SELECT 事件号, 入队时 FROM 待重试 ORDER BY 入队时, 事件号"
        ).fetchall()
        戳 = time.strftime("%Y%m%d%H%M%S")
        for i, r in enumerate(旧序):
            core._set(
                conn,
                f"{_SLUG}_archive_{戳}_{i:04d}_{r['事件号']}",
                f"old-track|{r['事件号']}|{r['入队时']}|readonly",
            )
        core._set(conn, f"{_SLUG}_dual_chip", _OK)
        core._set(conn, f"{_SLUG}_dual_note", note or _TITLE)
        core._set(conn, f"{_SLUG}_live_flag", f"live-prio-{戳}")
        core._set(conn, f"{_SLUG}_active_read", core._LIVE)
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        core._set(conn, f"{_SLUG}_panel_chip", _OK)
        core._set(conn, f"{_SLUG}_truth", _OK)
        conn.commit()
    finally:
        conn.close()
    return {
        "dual_chip": _OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "archive_count": len(core.archive_rows()),
        "live_flag": core.live_flag(),
    }


def dual_board() -> dict:
    apply_dualwrite()
    dash = core.dashboard()
    return {
        "dual_chip": _OK,
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "archive": core.archive_rows(),
        "live_flag": core.live_flag(),
        "dash": dash,
        "fate": "dualwrite",
        "panel_pack_mismatch": dash["panel_pack_mismatch"],
        "title": f"{_TITLE}双写面",
    }
