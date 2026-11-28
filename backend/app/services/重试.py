from __future__ import annotations
from app.db import 连接
from app.services import 投递, 签名目录
from app.services.入队 import _迁移待重试列


def _确保物化包(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 待重试("
        "事件号 TEXT PRIMARY KEY, 入队时 TEXT NOT NULL, 优先级 TEXT NOT NULL DEFAULT '普通')"
    )
    _迁移待重试列(conn)


def _读调度行(conn, 限制: int):
    """调度只认带优先级的读集合：物化包 JOIN 事件，按优先级、再按入队先后。

    旧序（只按入队时）在此无入口；即便外部把读轨回刷成 old_track，
    本函数也不提供那条旧序，调用方据此拒服务。
    """
    return conn.execute(
        "SELECT r.事件号 AS 事件号, r.优先级 AS 优先级, r.入队时 AS 入队时 "
        "FROM 待重试 r JOIN 事件 e ON e.事件号 = r.事件号 "
        "WHERE e.状态 IN ('待投','投递中') "
        "ORDER BY CASE r.优先级 WHEN '紧急' THEN 0 WHEN '高' THEN 1 "
        "WHEN '普通' THEN 2 WHEN '低' THEN 3 ELSE 2 END, r.入队时, r.事件号 "
        "LIMIT ?",
        (限制,),
    ).fetchall()


def 批量重试待投(限制: int = 20) -> dict:
    # 切流后若被回刷成只按先后的旧轨，调度拒绝服务，不静默按旧序投递。
    from app.services import prio
    if prio.拒回刷闸生效() and prio.active_read_ref() == prio._OLD:
        raise RuntimeError("读轨被回刷为旧序（只按入队先后），调度拒发，防止高优先继续垫底")

    conn = 连接()
    try:
        _确保物化包(conn)
        rows = _读调度行(conn, 限制)
        if not rows:
            # 物化包空时的兜底读集合同样带优先级，不允许退回纯先后序。
            rows = conn.execute(
                "SELECT 事件号, 优先级, 入队时 FROM 事件 "
                "WHERE 状态 IN ('待投','投递中') "
                "ORDER BY CASE 优先级 WHEN '紧急' THEN 0 WHEN '高' THEN 1 "
                "WHEN '普通' THEN 2 WHEN '低' THEN 3 ELSE 2 END, 入队时, 事件号 "
                "LIMIT ?",
                (限制,),
            ).fetchall()
        计划 = [dict(r) for r in rows]
    finally:
        conn.close()
    outs = []
    for r in 计划:
        try:
            outs.append(投递.投递一次(r["事件号"]))
        except ValueError as e:
            outs.append({"事件号": r["事件号"], "错误": str(e)})
    return {"条数": len(outs), "结果": outs, "签名规": 签名目录.签名规()}
