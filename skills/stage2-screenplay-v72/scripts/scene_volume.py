"""量化一条剧本里的画面与发声，独立于换行、时长栏和表演标签。不把字数换算成秒数。"""
from __future__ import annotations

import re

SPEECH = re.compile(r'^[^▲“”"\n]+?[：:]\s*[“"](.+)[”"]\s*$')
UNITS = re.compile(r'[\u3400-\u9fffA-Za-z0-9]')
META = ('场景：','环境信息：','人物/站位：','人物：','人物状态：','关键物品：','画面文字【','_::~')
# 用已完成样本的分布帮助审读。各档依据发声占比粗分，人物说话和事件数量无配额。
BANDS = {
    '画面主导': (200, 300, 350),
    '对话与画面并重': (170, 260, 300),
    '对白主导': (130, 190, 210),
}


# 时长来自已有的整场预演或生成设置。纯文本只提供参考量，不报预计秒数。
TARGET = (26, 28)
REGULAR = (24, 30)
BRIEF_MIN = 20
BRIEF_BODY = (120, 200)


def scene_timing(seconds: float) -> dict:
    """只检查整场输入秒数。较短完整场和短转折无需补戏。"""
    if not (isinstance(seconds, (int, float)) and not isinstance(seconds, bool)
            and 0 < seconds < float('inf')):
        raise ValueError('请提供大于零的有限秒数')
    if seconds > REGULAR[1]:
        kind = '超时'
    elif seconds >= REGULAR[0]:
        kind = '普通场'
    elif seconds >= BRIEF_MIN:
        kind = '较短完整场'
    else:
        kind = '短场'
    return dict(seconds=seconds, category=kind, in_target=TARGET[0] <= seconds <= TARGET[1])


def count_content(row: str) -> tuple[int, int, int]:
    row = row.strip()
    if not row or row.startswith(META):
        return 0, 0, 0
    if row.startswith('▲'):
        return len(UNITS.findall(row[1:])), 0, 0
    match = SPEECH.fullmatch(row)
    return (0, len(UNITS.findall(match[1])), 1) if match else (0, 0, 0)


def profile(visual: int, voiced: int, turns: int) -> dict:
    total = visual + voiced
    kind = ('画面主导' if 4*voiced <= total else
            '对白主导' if 20*voiced >= 11*total else '对话与画面并重')
    low, high, upper = BANDS[kind]
    # 提示复核独占的表演内容。不能因 ▲ 多就拆，也不能因发声少就忽略一串动作。
    # 发声密集时先提示试读。只有整场总量也越过该类的参考区间，才考虑自动预切。
    load = ('high' if total > upper or (total > high and voiced > 140) else
            'review' if total > high or voiced > 120 else 'normal')
    return dict(kind=kind, visual_chars=visual, voiced_chars=voiced, body_chars=total,
                speech_lines=turns, typical_range=[low, high], review=load)


def measure_scene(body: list[str]) -> dict:
    visual = voiced = turns = 0
    for row in body:
        a, v, n = count_content(row)
        visual += a
        voiced += v
        turns += n
    return profile(visual, voiced, turns)
