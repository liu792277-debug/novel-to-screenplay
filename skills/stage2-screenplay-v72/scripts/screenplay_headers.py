"""按剧情 RECORD 识别表头。只判断格式，缺行、错序等错误由校验器报告。"""
from __future__ import annotations

HEADERS_2 = ('场景：', '人物：')
HEADERS_5 = ('场景：', '环境信息：', '人物/站位：', '人物状态：', '关键物品：')


def detect_headers(rows: list[str]) -> tuple[str, ...]:
    if any(row.strip().startswith(HEADERS_5[1:]) for row in rows[:5]):
        return HEADERS_5
    return HEADERS_2
