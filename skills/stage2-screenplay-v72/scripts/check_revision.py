#!/usr/bin/env python3
"""只读对照已有剧本与优化稿，按原稿的标记、表头和场次检查格式与保留范围。"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
MARKERS = {START: '开始标记', END: '结束标记', SEP: '场次分隔符'}
HEAD = re.compile(r'^(场景|环境信息|环境|季节|时段|时间|天气|人物/站位|人物|人物状态|关键物品)[：:]')
CARD = re.compile(r'^(?:画面文字【|[（(]画面文字[）)])')
SPEECH = re.compile(r'([^▲\s（）：:“”"【】]+)（([^（）]+)）：“(.+)”')
LABEL = re.compile(r'[^▲\s（）：:“”"，,。！？；;]（[^（）]+）\s*[：:]\s*[“"]')
CHANNEL = re.compile(r'心声|内心独白|OS|画外音|旁白|电话|仅声音|视频(?:画面|通话|端)|群消息配音|录音|回放', re.I)
SENSITIVE = re.compile(
    r'群像|群体|仅背景|无对白|无台词|无声|幻形|化身|分身|变身|附身|隐身|[受负轻重]伤|昏迷|伪装|'
    r'(?:[零〇一二三四五六七八九十百千万两数多几\d]+|若干)[余多来]?\s*[人名位头只匹]|' + CHANNEL.pattern, re.I)


class Block(NamedTuple):
    kind: str
    line: int
    rows: list[str]


def blocks(text: str, errors: list | None = None) -> list[Block]:
    """仅以原有边界切段。连续正文归为一段，允许行数变化，保留原始行号。"""
    parts = []
    for no, row in enumerate(text.removeprefix('\ufeff').splitlines(), 1):
        if not row.strip():
            if errors is not None:
                errors.append(dict(code='blank_line', line=no, message='优化稿中有空行。'))
            continue
        if row.startswith(START) and row != START:
            parts.append(Block('同行开始标记', no, [START]))
            row = row[len(START):]
        key = row.strip()
        header = HEAD.match(key)
        if key in MARKERS:
            kind = MARKERS[key]
        elif header:
            kind = header[1]
        elif CARD.match(key):
            kind = '转场字卡'
        else:
            kind = '正文'
        if kind == '正文' and parts and parts[-1].kind == kind:
            parts[-1].rows.append(row)
        else:
            parts.append(Block(kind, no, [row]))
    return parts


def valid_body(row: str) -> bool:
    if any(marker in row for marker in MARKERS):
        return False
    if row.startswith('▲'):
        if not row[1:].strip() or re.match(r'▲\s*(?:修改说明|优化说明|改写说明|补充说明)[：:]', row):
            return False
    else:
        match = SPEECH.fullmatch(row)
        if not match or not match[2].strip() or not match[3].strip():
            return False
    # 台词外层引号只包一段。屏幕文字和嵌套引语中的署名不当作独立发声。
    depth = 0
    visible = []
    for ch in row:
        if ch == '”' and not depth:
            return False
        if not depth:
            visible.append(ch)
        if ch == '“':
            depth += 1
        elif ch == '”' and depth:
            depth -= 1
    if depth:
        return False
    exposed = ''.join(visible)
    if row.startswith('▲'):
        return '▲' not in exposed[1:] and not LABEL.search(exposed)
    return exposed.count('“') == 1


def channels(rows: list[str]) -> list[tuple[str, str]]:
    return [(m[1], tag) for row in rows if (m := SPEECH.fullmatch(row))
            for tag in CHANNEL.findall(m[2])]


def participant_cues(header: str) -> Counter:
    """把数量、状态及渠道与原人物对应，忽略单纯的位置说明和名单顺序。"""
    cues = Counter()
    people = re.split(r'[：:]', header.strip(), maxsplit=1)[1].strip().strip('【】')
    for entry in re.split(r'[；;、](?![^（]*）)', people):
        name = re.split(r'[（(]', entry, maxsplit=1)[0].strip()
        cues[name, '姓名'] += 1
        cues.update((name, tag) for tag in SENSITIVE.findall(entry))
    return cues


DAYPART = (r'白天|白昼|早晨|清晨|黎明|拂晓|破晓|早上|上午|正午|中午|午间|下午|午后|黄昏|'
           r'傍晚|入夜|夜晚|晚上|夜里|夜间|深夜|午夜|凌晨|日间|日|夜|[子丑寅卯辰巳午未申酉戌亥]时')
TIME_SLOT = re.compile(rf'(?:(?:当日|次日|翌日|同日|当晚|当夜|当天)?(?:{DAYPART})|当晚|当夜|'
                       r'清早|天亮|天黑|夜深|同一时刻|稍后|时段未明|时间未明|(?:[01]?\d|2[0-3])[:：][0-5]\d)')
TIME_SUFFIX = re.compile(rf'(?:（(?:{DAYPART})）|\((?:{DAYPART})\))(?=(?:（(?:闪回|回忆)）|\((?:闪回|回忆)\))?$)')
CARD_TIME = re.compile(
    rf'(?:(?:外界|塔内|洞天内|现实|秘境内)?(?:已过)?(?:约|近)?'
    rf'[数几两半一二三四五六七八九十百千万零〇\d]+个?(?:年|月|天|日|时辰|刻钟|小时|分钟)半?[后前]?'
    rf'(?:(?:{DAYPART}))?|次日|翌日|当日|当晚|同一时间|片刻后|不久后|稍后)')
LIGHT = re.compile(
    r'日光|阳光|月光|天光|星光|微光|柔光|光线|光影|清辉|月华|月色|日色|夜色|暮色|天色|晨光|'
    r'天幕|霞光|晚霞|朝霞|暮霞|赤霞|朝阳|夕阳|落日|斜阳|暖阳|晨曦|余晖|灯光|灯火|烛火|'
    r'灯影|树影|光幕|映亮|明亮|昏暗|夜幕|黑夜|漆黑|破晓|天亮|暗下|照亮')
# 动作句只允许在原位替换明暗短语。人物、数量、叙事动词、引文和句序仍须逐字保留。
LIGHT_PHRASE = re.compile(
    rf'(?:(?:澄澈|柔和|明亮|朦胧|清冷|淡淡|温暖|昏黄|微弱|明媚)的?)?'
    rf'(?:{LIGHT.pattern}|清晨|早晨|白天|上午|午后|下午|黄昏|傍晚|夜晚|深夜)(?:之中|之下|中|下|里)?(?:的|，)?')
NEUTRAL_PHRASE = re.compile(r'(?:窗外|窗前|山林|林间|树下|屋内|室内|室外)，?')


def light_action(a: str, b: str) -> bool:
    if not all(row.startswith('▲') and valid_body(row) for row in (a, b)):
        return False
    if re.findall(r'“[^”]*”|"[^"]*"|「[^」]*」', a) != re.findall(r'“[^”]*”|"[^"]*"|「[^」]*」', b):
        return False
    # 只比较有变化的一段，避免用同一句中未变的“月光”掩盖动作改写。
    def variants(row):
        for m in LIGHT_PHRASE.finditer(row):
            yield row[:m.start()], row[m.end():]
    for old, new in ((a, b), (b, a)):
        for left, right in variants(old):
            if not (new.startswith(left) and new.endswith(right) and len(new) >= len(left) + len(right)):
                continue
            change = new[len(left):len(new)-len(right)]
            if not change or LIGHT_PHRASE.fullmatch(change) or NEUTRAL_PHRASE.fullmatch(change):
                return True
    return False


def time_card(row: str):
    m = re.fullmatch(r'画面文字【([^【】▲“”]+)】([。.]?)', row)
    if not m or any(marker in row for marker in MARKERS):
        return None
    fields = [x.strip() for x in re.split('[，,]', m[1])]
    if not all(fields):
        return None
    places = [x for x in fields if not (TIME_SLOT.fullmatch(x) or CARD_TIME.fullmatch(x))]
    return (m[2], places) if len(places) < len(fields) else None


def time_change(kind: str, a: str, b: str) -> bool:
    """未识别的旧表头只允许原样保留。通过结构检查的改动仍需逐条复核语义。"""
    if kind == '正文':
        return light_action(a, b)
    if kind == '转场字卡':
        old, new = time_card(a), time_card(b)
        return bool(old and new and old[0] == new[0] and (not new[1] or old[1] == new[1]))
    if kind not in ('场景', '环境信息', '环境', '时间', '时段'):
        return False
    fields = []
    for row in (a, b):
        m = re.fullmatch(r'([^：:]+[：:])(【?)([^【】▲“”]+)(】?)', row)
        if not m or bool(m[2]) != bool(m[4]) or any(marker in row for marker in MARKERS):
            return False
        slots = re.split(r'[｜|]', m[3])
        if not all(x.strip() for x in slots):
            return False
        fields.append(((m[1], m[2], re.findall(r'[｜|]', m[3])), slots))
    (fmt, x), (other, y) = fields
    if fmt != other or len(x) != len(y):
        return False
    if kind == '场景':
        if len(x) not in (1, 4) or TIME_SUFFIX.sub('', x[0]) != TIME_SUFFIX.sub('', y[0]):
            return False
        if len(x) == 1:
            return True
        x, y = x[1:], y[1:]
    if kind in ('时段', '时间'):
        return len(x) == 1 and all(TIME_SLOT.fullmatch(z) for z in (x[0], y[0]))
    if len(x) != 3 or x[0] != y[0]:
        return False
    if x[1] != y[1] and not all(TIME_SLOT.fullmatch(z) for z in (x[1], y[1])):
        return False
    if x[2] == y[2]:
        return True
    # 忽略前后相同的描述，不能借“窗外日光照射，……”把下雨改成下雪。
    old, new = (re.split(r'[，。；,;]', value) for value in (x[2], y[2]))
    left = 0
    while left < min(len(old), len(new)) and old[left] == new[left]:
        left += 1
    old, new = old[left:], new[left:]
    while old and new and old[-1] == new[-1]:
        old.pop()
        new.pop()
    return any(LIGHT.search(part) for part in old + new)


def check_revision(original: str, revised: str, *, insert_only: bool = False, time_only: bool = False) -> dict:
    """保留原有格式。对白原意、人物身份与情节须另行通读。"""
    errors, warnings = [], []
    if time_only and insert_only:
        raise ValueError('只补对白与只修时空不能同时启用。')
    before, after = blocks(original, errors if time_only else None), blocks(revised, errors)
    if not before or not after:
        errors.append(dict(code='empty_input', line=1, message='原稿和优化稿都需有内容。'))
    for old, new in zip_longest(before, after):
        if old is None or new is None or old.kind != new.kind:
            expected = old.kind if old else '文件末尾'
            actual = new.kind if new else '文件末尾'
            errors.append(dict(code='structure', line=new.line if new else len(revised.splitlines()) + 1,
                               source_line=old.line if old else None,
                               message=f'原稿此处为{expected}，优化稿为{actual}。核对首尾、分隔符、字卡和表头次序。'))
            break  # 避免从第一个错位开始误报后面的每一场。
        kind = old.kind
        pos = dict(line=new.line, source_line=old.line)
        if time_only:
            if len(old.rows) != len(new.rows):
                errors.append(dict(**pos, code='structure', message='修正时空不得增减正文行。'))
                continue
            for offset, (a, b) in enumerate(zip(old.rows, new.rows)):
                if a == b:
                    continue
                where = dict(line=new.line + offset, source_line=old.line + offset, field=kind)
                if time_change(kind, a, b):
                    warnings.append(dict(**where, code='time_review', before=a, after=b,
                                         message='请对照原文和前后镜，核实时段、光源、卡名及动作是否连续。'))
                else:
                    errors.append(dict(**where, code='time_scope', message='改动超出时空修正范围或无法安全识别，须保留原行。'))
            continue
        if kind != '正文':
            if old.rows == new.rows:
                continue
            if not insert_only and kind in ('人物', '人物/站位', '人物状态', '关键物品'):
                if kind in ('人物', '人物/站位'):
                    prior = participant_cues(old.rows[0].strip())
                    current = participant_cues(new.rows[0].strip())
                    if prior == current:
                        continue
                    missing = [name for name, tag in prior - current if tag == '姓名' and name]
                    hint = '请核对人物姓名、群像数量、无对白标记、特殊状态和参与渠道。'
                    if missing:
                        hint = '原名单中未保留的姓名有' + '、'.join(missing) + '。' + hint
                else:
                    hint = f'请人工核对{kind}的变化。'
                warnings.append(dict(**pos, code='header_review', message=hint))
            else:
                errors.append(dict(**pos, code='changed_header', message=f'{kind}须按原行保留。'))
            continue
        if insert_only:
            remaining = iter(new.rows)
            for offset, row in enumerate(old.rows):
                if row not in remaining:
                    errors.append(dict(code='original_line', source_line=old.line + offset, line=new.line,
                                       message='只补模式下，原行须在原场内逐字、按原顺序保留。'))
                    break
        # 允许原稿既有的特殊行逐字沿用，不能拿另一场的特殊行抵扣。
        retained = Counter(old.rows)
        for offset, row in enumerate(new.rows):
            if retained[row]:
                retained[row] -= 1
            elif insert_only and row.startswith('▲'):
                errors.append(dict(code='insert_voice_only', line=new.line + offset,
                                   message='只补模式仅可插入发声行，不能新增 ▲ 画面。'))
            elif not valid_body(row):
                errors.append(dict(code='body_format', line=new.line + offset,
                                   message='新增或改写的正文须为 ▲ 画面或 姓名（表演）：“对白。”，不要附加说明。'))
        for offset, row in enumerate(new.rows):
            match = SPEECH.fullmatch(row)
            if match and len(re.findall(r'[一-鿿A-Za-z0-9]', match[3])) >= 55:
                warnings.append(dict(code='dialogue_beat_overload', line=new.line + offset,
                                     message='长段对白请连读，按换气和语意自然分开。锁定或只补模式下保留原行。'))
        if channels(old.rows) != channels(new.rows):
            warnings.append(dict(**pos, code='channel_review',
                                 message='本段特殊发声渠道或次数有变化，请核对说话人、心声及远程发声。'))
    return dict(ok=not errors, errors=errors, warnings=warnings)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path, help='原稿.txt')
    parser.add_argument('revised', type=Path, help='优化稿.txt')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--insert-only', action='store_true', help='原行逐字依序保留，只能插入发声行')
    mode.add_argument('--time-only', action='store_true', help='经授权仅修正时段、光照及原位字卡，逐行列出待核改动')
    args = parser.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        report = check_revision(args.original.read_text(encoding='utf-8-sig'),
                                args.revised.read_text(encoding='utf-8-sig'), insert_only=args.insert_only,
                                time_only=args.time_only)
    except (OSError, UnicodeError) as exc:
        report = dict(ok=False, errors=[dict(code='input_error', message=str(exc))], warnings=[])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
