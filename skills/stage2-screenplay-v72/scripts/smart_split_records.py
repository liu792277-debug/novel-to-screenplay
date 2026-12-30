#!/usr/bin/env python3
"""按问答和心声的边界预切分剧本。切分后需逐条核实新首拍的状态和物品。"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_volume import measure_scene, count_content, profile  # noqa: E402
from screenplay_headers import detect_headers  # noqa: E402

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
DIALOGUE_RE = re.compile(r'^([^▲\s（）：:]+)（([^（）\n]+)）：[“"](.+)[”"]$')


def voiced_len(line: str) -> int:
    m = DIALOGUE_RE.fullmatch(line.strip())
    if not m:
        return 0
    return len(re.findall(r'[\u4e00-\u9fff0-9A-Za-z]', m.group(3)))


def is_thought_line(line: str) -> bool:
    m = DIALOGUE_RE.fullmatch(line.strip())
    if not m:
        return False
    first_field = re.split(r'[，,；;＋+]', m.group(2))[0].strip().casefold()
    return first_field in ('心声', '内心独白', 'os')


def _legacy_split(body: list[str], target_chars: int = 110, max_lines: int | None = None) -> list[list[str]]:
    """只在显式传入旧参数时沿用字数切法。兼容旧调用中显式传入的 max_lines，从不切开画面段落。"""
    if target_chars < 1 or (max_lines is not None and max_lines < 1):
        raise ValueError('目标字数和行数必须为正整数')
    counts = [voiced_len(row) for row in body]
    total = sum(counts)
    if total <= int(target_chars * 1.3) and (max_lines is None or len(body) <= max_lines + 3):
        return [body]

    chunks: list[list[str]] = []
    first = used = 0
    remaining = total
    # Protect questions even when the response follows one or more reaction lines.
    # A run of action without a reply may itself be the answer.
    question_at = None
    for i, row in enumerate(body[:-1]):
        used += counts[i]
        remaining -= counts[i]
        nxt = body[i + 1]
        speech = DIALOGUE_RE.fullmatch(row)
        if speech and not is_thought_line(row):
            question_at = i if re.search(r'[?？][！!？?…—]*$', speech.group(3)) else None
        if remaining < 25 and len(body) - i - 1 < 3:
            continue
        if is_thought_line(nxt):
            continue
        if question_at is not None:
            if i == question_at or (i - question_at <= 3 and any(
                DIALOGUE_RE.fullmatch(x) and not is_thought_line(x)
                for x in body[i + 1:question_at + 5]
            )):
                continue
        if speech and speech.group(3).endswith(('——', '—')) and nxt.startswith('▲'):
            continue
        length = i + 1 - first
        line_limit = max_lines is not None and length >= max_lines
        past_limit = max_lines is not None and length >= max_lines + 2
        if ((used >= target_chars or line_limit)
                and (nxt.startswith('▲') or used >= target_chars + 25 or past_limit)):
            chunks.append(body[first:i+1])
            first, used = i+1, 0

    if body[first:]:
        chunks.append(body[first:])
    return chunks


def split_body_naturally(body: list[str], target_chars: int | None = None,
                         max_lines: int | None = None) -> list[list[str]]:
    """仅预切显著过密的内容，分割以行为界，保留所有原文及声音顺序。"""
    if target_chars is not None or max_lines is not None:
        return _legacy_split(body, 110 if target_chars is None else target_chars, max_lines)
    if measure_scene(body)['review'] != 'high' or len(body) < 2:
        return [body]
    n = len(body)
    legal = [True] * (n+1)
    sums = [(0,0,0)]
    for i, line in enumerate(body):
        sums.append(tuple(a+b for a,b in zip(sums[-1], count_content(line))))
        if i and (is_thought_line(line) or body[i-1].rstrip().endswith(('，', ',', '、', '：', ':'))):
            legal[i] = False
        speech = DIALOGUE_RE.fullmatch(line)
        if speech and not is_thought_line(line):
            text = speech.group(3)
            if i+1 < n and text.rstrip().endswith(('—','——')):
                legal[i+1] = False
            if re.search(r'[?？][！!？?…—]*$', text):
                for j in range(i+1, n):
                    if DIALOGUE_RE.fullmatch(body[j]) and not is_thought_line(body[j]):
                        for k in range(i+1,j+1):
                            legal[k] = False
                        break
    # 回看前后段，避免到了某一字数就硬切并留下几字短尾。
    cost = [float('inf')]*(n+1)
    back = [-1]*(n+1)
    cost[0] = 0.0
    for end in range(1,n+1):
        if not legal[end]:
            continue
        for start in range(end-1,-1,-1):
            if not legal[start]:
                continue
            a,v,c = (x-y for x,y in zip(sums[end], sums[start]))
            part = profile(a,v,c)
            low, high = part['typical_range']
            total = a+v
            penalty = 1 + (max(0,low-total)/low)**2 * 2
            penalty += (max(0,total-high)/60)**2 + (max(0,v-120)/30)**2
            if part['review'] == 'high':
                penalty += 6
            if start and not body[start].startswith('▲'):
                penalty += 1.5
            if start and body[start-1].startswith('▲'):
                penalty += .25
            if total < 50:
                penalty += 3
            if cost[start]+penalty < cost[end]:
                cost[end]=cost[start]+penalty
                back[end]=start
            if total>700:
                break
    result=[]
    stop=n
    while stop>0:
        start=back[stop]
        if start<0:
            return [body]
        result.append(body[start:stop])
        stop=start
    return result[::-1]


def smart_split_screenplay(text: str, target_chars: int | None = None, max_lines: int | None = None) -> str:
    lines = [ln.strip() for ln in text.removeprefix('\ufeff').splitlines() if ln.strip()]
    has_bounds = bool(lines and lines[0] == START and lines[-1] == END)
    inner = lines[1:-1] if has_bounds else lines

    groups: list[list[str]] = []
    cur: list[str] = []
    for ln in inner:
        if ln == SEP:
            groups.append(cur)
            cur = []
        else:
            cur.append(ln)
    groups.append(cur)

    out_groups: list[list[str]] = []
    for grp in groups:
        layout = detect_headers(grp)
        if len(grp) <= len(layout) or not all(grp[i].startswith(label) for i, label in enumerate(layout)):
            out_groups.append(grp)
            continue
        headers = grp[: len(layout)]
        body = grp[len(layout) :]
        sub_bodies = split_body_naturally(body, target_chars=target_chars, max_lines=max_lines)
        for sb in sub_bodies:
            out_groups.append(headers + sb)

    rebuilt: list[str] = [START] if has_bounds else []
    for i, g in enumerate(out_groups):
        if i > 0:
            rebuilt.append(SEP)
        rebuilt.extend(g)
    if has_bounds:
        rebuilt.append(END)
    return '\n'.join(rebuilt) + '\n'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input_file', type=Path, help='待智能找点切分的 V72 剧本文件')
    parser.add_argument('--output', type=Path, default=None, help='输出路径（默认覆盖原文件）')
    parser.add_argument('--target-chars', type=int, default=None, help='只用于兼容旧调用。省略时联合检查画面与发声量')
    args = parser.parse_args()

    raw = args.input_file.read_text(encoding='utf-8-sig')
    if args.target_chars is not None and args.target_chars < 1:
        parser.error('--target-chars 必须为正整数')
    result = smart_split_screenplay(raw, target_chars=args.target_chars)
    out_path = args.output or args.input_file
    out_path.write_text(result, encoding='utf-8')
    print(f'预切分完成：{out_path}')
    j = 0
    for section in result.split(SEP):
        rows = [ln.strip() for ln in section.splitlines() if ln.strip() not in ('', START, END)]
        if not rows or rows[0].startswith('画面文字【'):
            continue
        j += 1
        volume = measure_scene(rows)
        if volume['review'] == 'high':
            print(f'第 {j} 场仍偏密。请按事件检查整段动作或长对白的语意切口，未强行分割。')
        elif volume['review'] == 'review':
            print(f'第 {j} 场请试读并核对动作、发声、等待和反应能否在 30 秒内完成。')
    if result.count(SEP) > raw.count(SEP):
        print('新条沿用原表头。请根据切点前的实际结果核对站位、在场者、状态和物品后再定稿。')


if __name__ == '__main__':
    main()
