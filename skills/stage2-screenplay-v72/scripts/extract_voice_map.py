#!/usr/bin/env python3
"""读取种梦配音稿的固定声线，并核对正式稿和配音稿的逐句发声。"""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import zip_longest
from typing import NamedTuple
import argparse
import json
import re
from pathlib import Path

# 允许“角色（幼年）（声线，表演）”和半角标点。无声画面、元数据不登记为角色。
LINE = re.compile(r'^(?P<name>[^▲△【（(：:\s][^：:\n]*?)\s*[（(](?P<note>[^（）()\n]*)[）)]\s*[：:]\s*(?P<words>.+)$')
BARE = re.compile(r'^(?P<name>[^▲△【（(）：:，,。！？\s]+)\s*[：:]\s*(?P<words>.+)$')
NON_SPEECH = re.compile(
    r'^(?:场景|环境信息|人物/站位|人物状态|关键物品|人物|动作|画面|画面文字|画面动作|字幕|转场|字卡|'
    r'音效|音乐|消息内容|剧名|片名|集名|(?:手机|电脑|电视)?(?:屏幕|屏显|屏上)上?'
    r'(?:文字|显示|写着|出现|内容|弹出(?:一条)?消息)?)\s*[：:（(【]'
)
# 仅处理声线短语，不改变姓名中的年龄阶段或原稿内容。
VOICE_AGE = re.compile(r'(?:约|年约)?[\d零〇一二两三四五六七八九十百千]+(?:多|余|周)?\s*[岁歲](?:左右|上下)?')


def voice_text(value):
    return VOICE_AGE.sub('', value).strip(' ，,、：:；;+-—·\t')


LABEL = re.compile(r'(?:配音音色为|配音音色[：:]|基础声线[：:]|音色[：:])?\s*(.+)')
VOICE = re.compile(
    r'[\u3400-\u9fff]{0,28}'
    r'(?:男声|女声|童声|群声|人声|精灵声|机械音|电子音|少年音|少女音|童音|男音|女音|旁白音|系统音|男中音|女中音|男低音|女低音|男高音|女高音|精灵音)'
)
QUOTES = {'“': '”', '"': '"', '‘': '’', "'": "'", '「': '」', '『': '』'}
CHANNELS = {
    alias.casefold(): channel
    for channel, aliases in {
        '心声': ('心声', '内心', '内心独白', 'OS'),
        '画外音': ('画外音', 'VO'),
        '电话': ('电话', '电话声', '电话端', '电话中', '通话', '电话仅声音', '电话远程', '电话另一端'),
        '视频画面': ('视频画面', '视频端', '视频通话', '远程视频'),
        '录音': ('录音', '录音回放', '录音播放'),
        '群消息配音': ('群消息配音',),
        '旁白': ('旁白',),
        '回忆': ('回忆',),
        '回放': ('回放',),
        '弹幕配音': ('弹幕配音',),
        '仅声音': ('仅声音',),
    }.items() for alias in aliases
}


class Speech(NamedTuple):
    line: int
    name: str
    channel: str
    words: str


class ScriptReport(dict):
    """原行号与台词只用于两稿在内存中逐句核对，不改变已交付的 JSON 结构。"""
    def __init__(self, speeches: list[Speech], **payload):
        super().__init__(payload)
        self.speeches = speeches


def split_tags(note: str) -> list[str]:
    return [s.strip() for s in re.split(r'[,，、;；＋+]', note) if s.strip()]


def speech(line: int, name: str, tags: list[str], words: str) -> Speech:
    channels = {CHANNELS[t.casefold()] for t in tags if t.casefold() in CHANNELS}
    if any(t.startswith(('录音里', '录音中', '录音回放中')) for t in tags):
        channels.add('录音')
    if any(t.startswith('回放中') for t in tags):
        channels.add('回放')
    if len(channels) > 1:
        channels.discard('仅声音')
    words = words.strip()
    if len(words) >= 2 and QUOTES.get(words[0]) == words[-1]:
        words = words[1:-1].strip()
    return Speech(line, name.strip(), '、'.join(sorted(channels)) or '现场对白', words)


def extract_voice_map(text: str) -> dict:
    found = defaultdict(dict)
    lines, problems, speeches = Counter(), [], []
    for idx, raw in enumerate(text.lstrip('\ufeff').splitlines(), 1):
        row = raw.strip()
        if re.match(r'^第[0-9一二三四五六七八九十百零]+集', row):
            continue
        if NON_SPEECH.match(row):
            continue
        match = LINE.fullmatch(row) or BARE.fullmatch(row)
        if not match:
            continue
        name = match['name'].strip()
        tags = split_tags(match.groupdict().get('note', ''))
        speeches.append(speech(idx, name, tags, match['words']))
        lines[name] += 1
        where = f'第{idx}行'
        tag = next((t for t in tags if t.casefold() not in CHANNELS), '')
        item = LABEL.fullmatch(tag)
        key = voice_text(item[1]) if item else ''
        if not VOICE.fullmatch(key):
            problems.append(f'{where} {name} 缺少可识别的固定声线，请核对配音括号首项。')
            continue
        found[name].setdefault(key, where)
    if not lines:
        problems.append('没有识别到带配音标注的台词。')
    for name, versions in found.items():
        if len(versions) > 1:
            problems.append(f'{name} 的基础声线互相冲突，' + '、'.join(f'{v}（{pos}）' for v, pos in versions.items()))
    result = {k: next(iter(v)) for k, v in found.items() if len(v) == 1}
    return ScriptReport(speeches, ok=not problems, dialogue_count=sum(lines.values()), speaker_count=len(lines),
                        counts=dict(lines), voices=result, errors=problems)


def compare_speeches(formal: list[Speech], dubbed: list[Speech]) -> list[str]:
    problems = []
    for i, (a, b) in enumerate(zip_longest(formal, dubbed), 1):
        if a is None or b is None:
            extra, present, missing = (a, '正式稿', '配音稿') if b is None else (b, '配音稿', '正式稿')
            problems.append(f'第{i}句，{missing}缺少对应发声。{present}第{extra.line}行 {extra.name}（{extra.channel}）“{extra.words}”。')
            break
        if a[1:] == b[1:]:
            continue
        different = '、'.join(label for label, x, y in zip(('署名', '发声渠道', '台词正文'), a[1:], b[1:]) if x != y)
        problems.append(f'第{i}句{different}不一致，请核对顺序。正式稿第{a.line}行 {a.name}（{a.channel}）“{a.words}”，'
                        f'配音稿第{b.line}行 {b.name}（{b.channel}）“{b.words}”。')
        # 缺行会导致此后全部错位。先报告第一个切实可定位的差异，保留逐人行数提示。
        if len(formal) != len(dubbed):
            break
    return problems


def attach_voices(data: dict, report: dict) -> None:
    """从原稿解析的结果逐条核对，兼容旧调用方传入的纯统计字典。"""
    conflicts = data['conflicts']
    conflicts.extend(report['errors'])
    if hasattr(data, 'speeches') and hasattr(report, 'speeches'):
        conflicts.extend(compare_speeches(data.speeches, report.speeches))
    people = {c['name']: c for col in ('core_characters', 'individual_supporting_characters') for c in data[col]}
    for name in sorted(set(people) | set(report['counts'])):
        c = people.get(name)
        n = report['counts'].get(name, 0)
        if c is None or c['dialogue_count'] != n:
            conflicts.append(f'请核对署名和台词行数，{name} 在正式稿 {c["dialogue_count"] if c else 0} 行，配音稿 {n} 行。')
        if c is not None and name in report['voices']:
            c['voice_anchor'] = report['voices'][name]
    data['ok'] = bool(data['ok'] and not conflicts)
    data['voice_anchors'] = report['voices']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script',type=Path)
    parser.add_argument('--output',type=Path,help='只在校验通过时输出标准名到原声线的 JSON 映射')
    args=parser.parse_args()
    if args.output and args.script.resolve()==args.output.resolve():parser.error('声线表不能覆盖配音稿。')
    report=extract_voice_map(args.script.read_text(encoding='utf-8-sig'))
    if args.output and report['ok']:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report['voices'],ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['ok'] else 1

if __name__=='__main__':
    raise SystemExit(main())
