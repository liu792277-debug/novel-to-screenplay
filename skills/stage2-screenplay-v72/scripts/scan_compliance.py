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
    extract_quotes_with_lines,
    load_compliance_map,
    scan_text_compliance,
)

CHAPTER_HEADING_RE = re.compile(r'^\s*(第[零一二三四五六七八九十百千万0-9]+[章节回卷]\b.*|_::~CHAPTER::~_)\s*$')


def split_chapters(text: str) -> list[dict]:
    lines = text.splitlines()
    chapters: list[dict] = []
    cur_title = '第1部分（首章）'
    cur_start = 1
    cur_lines: list[str] = []

    for idx, line in enumerate(lines, 1):
        if CHAPTER_HEADING_RE.match(line) and cur_lines:
            body = '\n'.join(cur_lines).strip()
            if body:
                chapters.append({
                    'title': cur_title,
                    'start_line': cur_start,
                    'char_count': len(re.sub(r'\s+', '', body)),
                    'quote_count': len(extract_quotes_with_lines(body)),
                })
            cur_title = line.strip()
            cur_start = idx
            cur_lines = []
        else:
            cur_lines.append(line)

    body = '\n'.join(cur_lines).strip()
    if body:
        chapters.append({
            'title': cur_title,
            'start_line': cur_start,
            'char_count': len(re.sub(r'\s+', '', body)),
            'quote_count': len(extract_quotes_with_lines(body)),
        })
    return chapters


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('novel_file', type=Path, help='待扫描的小说原文 txt/md 路径')
    parser.add_argument('--compliance', type=Path, default=None, help='可选：已确认的 01_合规与现实别名映射表.json')
    parser.add_argument('--output', type=Path, default=None, help='可选：输出 JSON 扫描报告路径')
    args = parser.parse_args()

    if not args.novel_file.exists():
        raise SystemExit(f'找不到原文文件：{args.novel_file}')

    text = args.novel_file.read_text(encoding='utf-8-sig')
    compliance_data = load_compliance_map(args.compliance)
    scan_res = scan_text_compliance(text, compliance_data, title_hint=args.novel_file.stem)
    chapters = split_chapters(text)
    quotes = extract_quotes_with_lines(text)

    geo_map = compliance_data.get('geo_mappings', {})
    alias_map = compliance_data.get('alias_mappings', {})
    merged_geo_candidates = {**scan_res['geo_hits'], **scan_res.get('heuristic_place_hits', {})}
    unconfirmed_geo = {k: v for k, v in merged_geo_candidates.items() if k not in geo_map}
    unconfirmed_alias = {k: v for k, v in scan_res['alias_hits'].items() if k not in alias_map}
    trope_assessment = scan_res.get('title_and_trope_assessment', {})
    title_confirmed = bool(compliance_data.get('title_and_track_confirmed', False))

    requires_user_confirmation = bool(
        unconfirmed_geo
        or unconfirmed_alias
        or scan_res['profanity_hits']
        or scan_res['plot_risk_hits']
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
        'mapping_validation_issues': scan_res['mapping_issues'],
    }

    output_json = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output_json, encoding='utf-8')
    print(output_json)


if __name__ == '__main__':
    main()
