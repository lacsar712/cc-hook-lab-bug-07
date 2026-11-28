"""争用失败测（队红）：东西两路同时入队，一高一低，排序键互相盖住。

缺陷形态：入队各写各的共享排序键，后到者静默覆盖先到者，
高优先虽被收下（静默成功），调度时继续垫底。
正确做法是把优先级物化到“每行各自”的列上，并发写互不盖键。
"""
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ['数据目录'] = _tmp
os.environ['夹具目录'] = str(Path(__file__).resolve().parents[2] / 'fixtures')

from app import seed
from app.db import 连接
from app.services import 入队, 签名目录


def setup_module():
    seed.初始化库()


def test_两路并发入队_排序键不得互相盖住_队红():
    import app.services.入队 as 入队模块
    import app.services.时间 as 时间模块
    原刻 = 时间模块.此刻

    def 一轮(轮号: int):
        固定时 = f'2026-11-27T02:{轮号:02d}:00Z'
        时间模块.此刻 = lambda: 固定时
        入队模块.此刻 = 时间模块.此刻
        低号 = f'EVT-PRIO-C{轮号}-LOW'
        急号 = f'EVT-PRIO-C{轮号}-URGENT'
        西路 = {
            '事件类型': 'order.shipped', '端点键': 'ep-notify',
            '载荷摘要': f'c-west-{轮号}', '优先级': '低', '事件号': 低号,
        }
        东路 = {
            '事件类型': 'invoice.failed', '端点键': 'ep-audit',
            '载荷摘要': f'c-east-{轮号}', '优先级': '紧急', '事件号': 急号,
        }
        # 双会话：两个线程各自打开独立连接，同一刻并发写。
        with ThreadPoolExecutor(max_workers=2) as pool:
            结果 = list(pool.map(lambda 体: 入队.建事件(体), [西路, 东路]))
        return 低号, 急号, 结果

    try:
        全部对 = []
        for 轮号 in range(5):
            低号, 急号, _ = 一轮(轮号)
            全部对.append((低号, 急号))
    finally:
        时间模块.此刻 = 原刻
        入队模块.此刻 = 原刻

    conn = 连接()
    try:
        for 低号, 急号 in 全部对:
            # 每行各自持有自己的优先级，谁也不许盖掉谁。
            低行 = conn.execute(
                'SELECT 优先级 FROM 待重试 WHERE 事件号=?', (低号,)
            ).fetchone()
            急行 = conn.execute(
                'SELECT 优先级 FROM 待重试 WHERE 事件号=?', (急号,)
            ).fetchone()
            assert 低行 is not None and 低行['优先级'] == '低', f'{低号} 排序键被并发写盖住'
            assert 急行 is not None and 急行['优先级'] == '紧急', f'{急号} 排序键被并发写盖住'
    finally:
        conn.close()

    # 静默成功后高优先也不许垫底：每一对里紧急都得排到低前面。
    调度号 = [r['事件号'] for r in 签名目录.待重试调度序()]
    for 低号, 急号 in 全部对:
        assert 急号 in 调度号 and 低号 in 调度号, '并发入队有行丢失'
        assert 调度号.index(急号) < 调度号.index(低号), (
            f'排序键互盖导致高优先继续垫底：{急号} 排在 {低号} 之后'
        )
