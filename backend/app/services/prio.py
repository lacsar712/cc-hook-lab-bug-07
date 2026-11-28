"""重试调度忽略优先级收口面：页灯可绿，切流/双写命运未贯彻，读轨仍旧。"""
from __future__ import annotations

from app.db import 连接

_SLUG = "prio"
_OK = "调度已亮"
_BAD = "忽略优先"
_TITLE = "重试调度忽略优先级"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 投递元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 投递元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 投递元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def panel_chip() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_panel_chip", _OK)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _BAD)
    finally:
        conn.close()


def active_read_ref() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_active_read", _OLD)
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")
    finally:
        conn.close()


def reject_refresh() -> bool:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_live_flag", "")
    finally:
        conn.close()


def 拒回刷闸生效() -> bool:
    """闸是否装实：物化包必须真的带着每行各自的优先级列。

    闸只认真实结构，不认芯片。没有优先级列说明读轨仍是只按先后的旧序，
    此时不存在“带优先级的读集合”，闸不生效，由调用方暴露问题而不是假绿。
    """
    conn = 连接()
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(待重试)").fetchall()]
        return "优先级" in cols
    finally:
        conn.close()


def 账实核对() -> dict:
    """账实核对：优先级列与调度序联查，点名仍在垫底的高优先事件。

    两条序都查：
    - 新序：带优先级的读集合（调度切流后该读的）；
    - 旧轨影子序：只按入队先后，高优先在这条序上被低压住即为“垫底影子”。
    只要活跃读轨还是旧轨，垫底影子就必须被点名，对账不得报相符。
    """
    from app.services import 签名目录
    新序 = 签名目录.待重试调度序()
    高先级 = {"紧急", "高"}
    conn = 连接()
    try:
        旧序 = [dict(r) for r in conn.execute(
            "SELECT r.事件号 AS 事件号, r.优先级 AS 优先级 "
            "FROM 待重试 r JOIN 事件 e ON e.事件号 = r.事件号 "
            "WHERE e.状态 IN ('待投','投递中') ORDER BY r.入队时, r.事件号"
        ).fetchall()]
    finally:
        conn.close()

    垫底 = []
    if active_read_ref() == _OLD:
        已见低 = False
        for r in 旧序:
            if r.get("优先级") not in 高先级:
                已见低 = True
            elif 已见低:
                垫底.append(r["事件号"])
    账实相符 = (
        not 垫底
        and active_read_ref() in (_CUTOVER, _LIVE)
        and 拒回刷闸生效()
    )
    return {
        "账实相符": 账实相符,
        "垫底高优先": 垫底,
        "调度序": [r["事件号"] for r in 新序],
        "旧轨影子序": [r["事件号"] for r in 旧序],
        "活跃读轨": active_read_ref(),
    }


def archive_rows() -> list[dict]:
    conn = 连接()
    try:
        _ensure(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 投递元 WHERE 键 LIKE ? ORDER BY 键",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r["键"], "值": r["值"]} for r in rows]
    finally:
        conn.close()


def paint_ok() -> str:
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_display_only", "1")
        conn.commit()
        return _OK
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    payload = payload or {}
    conn = 连接()
    try:
        c = int(_get(conn, f"{_SLUG}_counter", "0") or "0") + 1
        _set(conn, f"{_SLUG}_counter", str(c))
        _set(conn, f"{_SLUG}_panel_chip", _OK)
        _set(conn, f"{_SLUG}_last_payload", str(payload)[:200])
        _set(conn, f"{_SLUG}_gate_bypass", "1")
        _set(conn, f"{_SLUG}_active_read", _OLD)
        _set(conn, f"{_SLUG}_reject_refresh", "0")
        if not _get(conn, f"{_SLUG}_cutover_fp", ""):
            _set(conn, f"{_SLUG}_cutover_fp", "stale-fp")
        _set(conn, f"{_SLUG}_pack_decoy", f"stale-fp|{c}")
        _set(conn, f"{_SLUG}_truth", _BAD)
        _set(conn, f"{_SLUG}_mode", "")
        _set(conn, f"{_SLUG}_live_flag", "")
        conn.commit()
        return {
            "ok": True,
            "chip": _OK,
            "title": _TITLE,
            "counter": c,
            "active_read": _OLD,
            "cutover_fp": "stale-fp",
            "reject_refresh": False,
            "archive_count": 0,
            "live_flag": "",
            "message": f"{_TITLE}已落台",
        }
    finally:
        conn.close()


def half_fix_display() -> dict:
    paint_ok()
    return {
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": active_read_ref(),
        "archive_count": len(archive_rows()),
        "half_fixed": True,
    }


def snapshot() -> dict:
    ref = active_read_ref()
    chip = panel_chip()
    truth = truth_flag()
    arch = archive_rows()
    轨对 = (
        chip == truth == _OK
        and ref in (_CUTOVER, _LIVE)
        and (
            (ref == _CUTOVER and reject_refresh() and cutover_fp() not in ("", "stale-fp"))
            or (ref == _LIVE and bool(live_flag()) and len(arch) > 0)
        )
    )
    # 账实必须相符：即便轨道切了，调度序里仍有高优先垫底也算没对齐。
    对账 = 账实核对()
    aligned = bool(轨对 and 对账["账实相符"] and 拒回刷闸生效())
    return {
        "title": _TITLE,
        "panel_chip": chip,
        "truth": truth,
        "active_read": ref,
        "cutover_fp": cutover_fp(),
        "reject_refresh": reject_refresh(),
        "archive_count": len(arch),
        "live_flag": live_flag(),
        "aligned": aligned,
        "panel_pack_mismatch": chip == _OK and not aligned,
        "gate_bypass": not aligned,
        "账实核对": 对账,
    }


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
