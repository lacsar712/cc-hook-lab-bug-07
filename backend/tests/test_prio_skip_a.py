"""失败测甲（尾红）：高优先落在队尾。

复现两处缺陷：
1. 入队没把优先级写进待重试行（物化包缺优先级列）；
2. 重试排序只看入队先后，高优先即便后到也应排到最前，实际垫在队尾。

修复前本文件必须失败；禁止无复现就改页面顺序。
"""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ['数据目录'] = _tmp
os.environ['夹具目录'] = str(Path(__file__).resolve().parents[2] / 'fixtures')

from app import seed
from app.db import 连接
from app.services import 入队, 夹具, 签名目录


def setup_module():
    seed.初始化库()


def test_高优先落在队尾_尾红():
    # 夹具键：高优先落在队尾 —— 低、普通、紧急依次入队，时刻打平，逼出纯排序缺陷。
    体 = 夹具.读取('优先级排队样例')
    固定时 = '2026-11-27T00:00:00Z'

    import app.services.入队 as 入队模块
    import app.services.时间 as 时间模块
    原刻 = 时间模块.此刻
    时间模块.此刻 = lambda: 固定时
    入队模块.此刻 = 时间模块.此刻
    try:
        for item in 体['事件']:
            入队.建事件(item)
    finally:
        时间模块.此刻 = 原刻
        入队模块.此刻 = 原刻

    # ① 入队必须把优先级写进待重试物化行，不能只寄在事件表。
    conn = 连接()
    try:
        列 = [r[1] for r in conn.execute('PRAGMA table_info(待重试)').fetchall()]
        assert '优先级' in 列, '待重试行未物化优先级，入队没把优先级写进待重试行'
        行 = conn.execute(
            "SELECT 优先级 FROM 待重试 WHERE 事件号='EVT-PRIO-A-URGENT'"
        ).fetchone()
        assert 行 is not None and 行['优先级'] == '紧急'
    finally:
        conn.close()

    # ② 重试调度顺序：紧急必须在普通、低之前，而不是按入队先后垫在队尾。
    调度序 = 签名目录.待重试调度序()
    号列 = [r['事件号'] for r in 调度序]
    关注 = [x for x in 号列 if x.startswith('EVT-PRIO-A-')]
    assert 关注 == [
        'EVT-PRIO-A-URGENT',
        'EVT-PRIO-A-NORMAL',
        'EVT-PRIO-A-LOW',
    ], f'高优先仍垫在队尾，实际调度序：{关注}'

    # ③ 入队列表（队列表读集合）同样必须把高优先排到前面。
    列表序 = [r['事件号'] for r in 签名目录.事件列表() if r['事件号'].startswith('EVT-PRIO-A-')]
    assert 列表序[0] == 'EVT-PRIO-A-URGENT', f'入队列表高优先未在前：{列表序}'
