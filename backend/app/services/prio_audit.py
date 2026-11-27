"""重试调度忽略优先级读轨审计。"""
from __future__ import annotations

from app.services import prio as core
from app.services import prio_cutover as cutover
from app.services import prio_dualwrite as dual


def audit_summary() -> dict:
    return {
        "title": "重试调度忽略优先级审计",
        "core": core.dashboard(),
        "cutover": cutover.board(),
        "dualwrite": dual.dual_board(),
        "half": core.half_fix_display(),
    }
