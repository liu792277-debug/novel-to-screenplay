#!/usr/bin/env python3
"""Stage 0 Pre-Scanner: scan novel text for real geo names, brand/platform aliases, profanity, violating plot cues, and chapter/quote baselines."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compliance_rules import (  # noqa: E402
    approved_whitelist,
    extract_quotes_with_lines,
    load_compliance_map,
    mappings_confirmed,
    scan_minor_context_redlines,
    scan_text_compliance,
)

CHAPTER_SEP = '_::~CHAPTER::~_'
CHAPTER_HEADING_RE = re.compile(
    r'^\s*(?:#{1,6}\s*)?第[零〇一二两三四五六七八九十百千万0-9]+(?:章|[节回卷]\b)'
)
BOOK_INFO_RE = re.compile(r'^(?:书籍信息|书名[：:]|作者[：:]|《[^》]+》$)')


def chapter_bodies(text: str) -> list[tuple[str, int, str]]:
    """前置扫描和精修对照以相同的章名和正文计数，排除书籍信息头。"""
    lines = text.removeprefix('\ufeff').splitlines()
    chapters = []
    cur_title = '第1部分（首章）'
    cur_start = 1
    cur_lines: list[str] = []
    has_heading = False
    for idx, line in enumerate(lines, 1):
        if CHAPTER_HEADING_RE.match(line) or line.strip() == CHAPTER_SEP:
            body = '\n'.join(cur_lines).strip()
            if body and (has_heading or not BOOK_INFO_RE.match(body)):
                chapters.append((cur_title, cur_start, body))
            has_heading = True
            cur_title = line.strip()
            cur_start = idx
            cur_lines = []
        else:
            cur_lines.append(line)

    body = '\n'.join(cur_lines).strip()
    if body:
        chapters.append((cur_title, cur_start, body))
    return chapters


def split_chapters(text: str) -> list[dict]:
    return [
        {'title': title, 'start_line': start, 'char_count': len(re.sub(r'\s+', '', body)),
         'quote_count': len(extract_quotes_with_lines(body))}
        for title, start, body in chapter_bodies(text)
    ]


def novel_minor_redlines(text: str, compliance_data: dict) -> list[dict]:
    """保留原行号，旧版 25 行滑窗仅在同一章内滚动。"""
    whitelist = approved_whitelist(compliance_data)
    hits = {}
    chapter = []
    for number, line in enumerate(text.removeprefix('\ufeff').splitlines() + [CHAPTER_SEP], 1):
        if line.strip() == CHAPTER_SEP or CHAPTER_HEADING_RE.match(line):
            for start in range(0, len(chapter), 15):
                for mv in scan_minor_context_redlines(chapter[start:start + 25], whitelist):
                    hits[mv['line'], mv['hit']] = mv
            chapter = []
        if line.strip() != CHAPTER_SEP:
            chapter.append((number, line))
    return list(hits.values())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('novel_file', type=Path, help='待扫描的小说原文 txt/md 路径')
    parser.add_argument('--compliance', type=Path, default=None, help='可选：已确认的 01_合规与现实别名映射表.json')
    parser.add_argument('--output', type=Path, default=None, help='可选：输出 JSON 扫描报告路径')
    args = parser.parse_args()

    try:
        text = args.novel_file.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        parser.error(f'无法读取原文：{exc}')
    if not text.strip():
        parser.error('原文为空，无法扫描')
    try:
        compliance_data = load_compliance_map(args.compliance)
    except (OSError, ValueError) as exc:
        parser.error(f'无法读取 --compliance 指定的映射表 {args.compliance}：{exc}')
    scan_res = scan_text_compliance(text, compliance_data, title_hint=args.novel_file.stem)
    chapters = split_chapters(text)
    quotes = extract_quotes_with_lines(text)
    minor_hits = novel_minor_redlines(text, compliance_data)

    confirmed = mappings_confirmed(compliance_data)
    geo_map = compliance_data.get('geo_mappings', {}) if confirmed else {}
    alias_map = compliance_data.get('alias_mappings', {}) if confirmed else {}
    merged_geo_candidates = {**scan_res['geo_hits'], **scan_res.get('heuristic_place_hits', {})}
    unconfirmed_geo = {k: v for k, v in merged_geo_candidates.items() if k not in geo_map}
    unconfirmed_alias = {k: v for k, v in scan_res['alias_hits'].items() if k not in alias_map}
    trope_assessment = scan_res.get('title_and_trope_assessment', {})
    title_confirmed = confirmed and compliance_data.get('title_and_track_confirmed') is True

    requires_user_confirmation = bool(
        unconfirmed_geo
        or unconfirmed_alias
        or scan_res['profanity_hits']
        or scan_res['plot_risk_hits']
        or minor_hits
        or scan_res['mapping_issues']
        or (trope_assessment.get('title_clickbait_hits') and not title_confirmed)
    )

    report = {
        'file': str(args.novel_file),
        'total_non_whitespace_chars': len(re.sub(r'\s+', '', text)),
        'total_chapters_detected': len(chapters),
        'total_quoted_speeches': len(quotes),
        'chapters': chapters,
        'requires_stage0_confirmation': requires_user_confirmation,
        'title_and_trope_assessment': trope_assessment,
        'unconfirmed_geo_names': unconfirmed_geo,
        'unconfirmed_real_aliases': unconfirmed_alias,
        'profanity_hits': scan_res['profanity_hits'],
        'violation_plot_cues': scan_res['plot_risk_hits'],
        'minor_redline_hits': minor_hits,
        'sensitive_visual_hits': scan_res['sensitive_visual_hits'],
        'sensitive_gaze_hits': scan_res['sensitive_gaze_hits'],
        'wording_review': scan_res['wording_review'],
        'mapping_validation_issues': scan_res['mapping_issues'],
    }

    output_json = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output_json, encoding='utf-8')
    print(output_json)


if __name__ == '__main__':
    main()
