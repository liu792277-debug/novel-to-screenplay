#!/usr/bin/env python3
"""Smart natural-boundary splitter for V72 screenplays: splits any oversized RECORD (>30s) at a clean turn boundary while preserving the 2-line header (场景：+ 人物：) intact."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
HEADERS = ('场景：', '人物：')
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


def split_body_naturally(body: list[str], target_chars: int = 110, max_lines: int = 13) -> list[list[str]]:
    """Split a long scene body into 20-30s chunks at natural beat boundaries without breaking ▲+心声 pairs or questions."""
    total_chars = sum(voiced_len(ln) for ln in body)
    if total_chars <= int(target_chars * 1.3) and len(body) <= max_lines + 3:
        return [body]

    chunks: list[list[str]] = []
    cur: list[str] = []
    cur_chars = 0

    for idx, ln in enumerate(body):
        cur.append(ln)
        cur_chars += voiced_len(ln)
        remaining = body[idx + 1 :]
        if not remaining:
            break

        rem_chars = sum(voiced_len(r) for r in remaining)
        # Never cut if remaining tail would be a tiny fragment (<25 chars and <3 lines)
        if rem_chars < 25 and len(remaining) < 3:
            continue
        # Never cut right before a 心声 line (since 心声 requires its preceding ▲ line!)
        if is_thought_line(remaining[0]):
            continue
        # Never cut immediately on a question line if the very next line is the direct answer
        if ln.endswith(('？”', '?”')) and DIALOGUE_RE.fullmatch(remaining[0]):
            continue

        # Prefer cutting right before a new ▲ action beat or after reaching target budget
        next_starts_new_beat = remaining[0].startswith('▲')
        if (cur_chars >= target_chars or len(cur) >= max_lines) and (next_starts_new_beat or cur_chars >= target_chars + 25 or len(cur) >= max_lines + 2):
            chunks.append(cur)
            cur = []
            cur_chars = 0

    if cur:
        chunks.append(cur)
    return chunks


def smart_split_screenplay(text: str, target_chars: int = 110, max_lines: int = 13) -> str:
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
        if len(grp) <= len(HEADERS) or not all(grp[i].startswith(HEADERS[i]) for i in range(len(HEADERS))):
            out_groups.append(grp)
            continue
        headers = grp[: len(HEADERS)]
        body = grp[len(HEADERS) :]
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
    parser.add_argument('--target-chars', type=int, default=110, help='单条目标发声字数（默认110字≈26秒）')
    args = parser.parse_args()

    raw = args.input_file.read_text(encoding='utf-8-sig')
    result = smart_split_screenplay(raw, target_chars=args.target_chars)
    out_path = args.output or args.input_file
    out_path.write_text(result, encoding='utf-8')
    print(f'已完成自然气口智能切分并补全两行全能表头：{out_path}')


if __name__ == '__main__':
    main()
