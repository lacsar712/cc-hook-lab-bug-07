"""失败测乙（优红）：调度对账不得把垫底影子误标成“已按优先级提前”。

半修只刷页面芯片、不改读轨时，概览仍报对齐 = 假绿。
真正的收口必须：切流账册锁指纹、调度拒回刷旧序，且账实核对相符。
"""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ['数据目录'] = _tmp
os.environ['夹具目录'] = str(Path(__file__).resolve().parents[2] / 'fixtures')

import pytest

from app import seed
from app.services import 入队, 签名目录
from app.services import prio
from app.services import prio_cutover as 切流
from app.services import 重试


def setup_module():
    seed.初始化库()


def _造垫底影子():
    固定时 = '2026-11-27T01:00:00Z'
    import app.services.入队 as 入队模块
    import app.services.时间 as 时间模块
    原刻 = 时间模块.此刻
    时间模块.此刻 = lambda: 固定时
    入队模块.此刻 = 时间模块.此刻
    try:
        入队.建事件({
            '事件类型': 'order.shipped', '端点键': 'ep-notify',
            '载荷摘要': 'prio-b-low', '优先级': '低', '事件号': 'EVT-PRIO-B-LOW',
        })
        入队.建事件({
            '事件类型': 'invoice.failed', '端点键': 'ep-audit',
            '载荷摘要': 'prio-b-urgent', '优先级': '紧急', '事件号': 'EVT-PRIO-B-URGENT',
        })
    finally:
        时间模块.此刻 = 原刻
        入队模块.此刻 = 原刻


def test_垫底影子不得被对账误标为已提前_优红():
    _造垫底影子()

    # 芯片是绿的，但读轨仍是 old_track —— 概览不得报“对齐”。
    snap = prio.snapshot()
    assert snap['panel_chip'] == '调度已亮'
    assert snap['aligned'] is False
    概览 = 签名目录.概览()
    assert 概览['prio_对齐'] is False, '高优先实际垫底，概览却报对齐：假绿'

    # 半修只动页面灯，账实依旧不符，不能翻绿。
    prio.half_fix_display()
    assert prio.snapshot()['aligned'] is False

    # 账实核对：必须点名仍在垫底的高优先事件。
    对账 = prio.账实核对()
    assert 对账['账实相符'] is False
    assert 'EVT-PRIO-B-URGENT' in 对账['垫底高优先']

    # 假动作把读轨回刷成旧序，调度必须拒绝按旧序服务。
    prio.commit_action({})
    assert prio.active_read_ref() == 'old_track'
    with pytest.raises(RuntimeError):
        重试.批量重试待投()

    # 真正收口：切流账册锁指纹、拒回刷，调度改读带优先级的读集合。
    切流.锁指纹切流()
    snap2 = prio.snapshot()
    assert snap2['active_read'] == 'cutover_book'
    assert snap2['reject_refresh'] is True
    assert snap2['cutover_fp'] not in ('', 'stale-fp')
    assert snap2['aligned'] is True

    对账2 = prio.账实核对()
    assert 对账2['账实相符'] is True
    assert 对账2['垫底高优先'] == []
    序 = [r['事件号'] for r in 签名目录.待重试调度序() if r['事件号'].startswith('EVT-PRIO-B-')]
    assert 序 == ['EVT-PRIO-B-URGENT', 'EVT-PRIO-B-LOW']
    assert 签名目录.概览()['prio_对齐'] is True
