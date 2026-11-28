from __future__ import annotations
import uuid
from app.db import 连接
from app.services import 校验
from app.services.时间 import 此刻

# 统一排序口径：数值越小越靠前。入队物化与重试调度共用，
# 不允许两边各写各的排序键（曾导致并发入队时键互相盖住）。
优先级序 = {"紧急": 0, "高": 1, "普通": 2, "低": 3}


def 优先级排序值(优先级: str) -> int:
    return 优先级序.get(str(优先级 or "普通"), 2)


def _迁移待重试列(conn) -> None:
    """旧库的待重试表没有优先级列，原地补上并从事件表回填，杜绝半修空表。"""
    列 = [r[1] for r in conn.execute("PRAGMA table_info(待重试)").fetchall()]
    if "优先级" not in 列:
        conn.execute("ALTER TABLE 待重试 ADD COLUMN 优先级 TEXT NOT NULL DEFAULT '普通'")
        conn.execute(
            "UPDATE 待重试 SET 优先级=("
            "SELECT 事件.优先级 FROM 事件 WHERE 事件.事件号=待重试.事件号)"
        )


def 建事件(body: dict) -> dict:
    类型 = 校验.非空("事件类型", body.get("事件类型"))
    端点键 = 校验.非空("端点键", body.get("端点键"))
    摘要 = str(body.get("载荷摘要") or "")
    优先级 = str(body.get("优先级") or "普通")
    事件号 = str(body.get("事件号") or f"EVT-{uuid.uuid4().hex[:10]}")
    t = 此刻()
    conn = 连接()
    try:
        ep = conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone()
        if not ep:
            raise ValueError("端点不存在")
        if int(ep["启用"]) != 1:
            raise ValueError("端点已停用，拒绝入队")
        if conn.execute("SELECT 1 FROM 事件 WHERE 事件号=?", (事件号,)).fetchone():
            raise ValueError("事件号已存在")
        conn.execute(
            "INSERT INTO 事件(事件号,事件类型,端点键,载荷摘要,优先级,状态,入队时,更新时) VALUES (?,?,?,?,?,?,?,?)",
            (事件号, 类型, 端点键, 摘要, 优先级, "待投", t, t),
        )
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (t, "入队", 事件号, 类型))
        # 待重试是调度直接读的物化包：优先级必须随物化物化进来，
        # 不能只寄在事件表，否则重试排序只认入队先后，高优先永远垫底。
        conn.execute(
            "CREATE TABLE IF NOT EXISTS 待重试("
            "事件号 TEXT PRIMARY KEY, 入队时 TEXT NOT NULL, 优先级 TEXT NOT NULL DEFAULT '普通')"
        )
        _迁移待重试列(conn)
        conn.execute(
            "INSERT INTO 待重试(事件号, 入队时, 优先级) VALUES (?, ?, ?) "
            "ON CONFLICT(事件号) DO UPDATE SET 入队时=excluded.入队时, 优先级=excluded.优先级",
            (事件号, t, 优先级),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone())
    finally:
        conn.close()
