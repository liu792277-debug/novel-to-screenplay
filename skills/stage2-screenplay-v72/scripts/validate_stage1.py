#!/usr/bin/env python3
"""Stage 1 Validator: audit refined dramaticized novel prose against raw source and V72 Stage 1 rules."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from story_review import review_chapters  # noqa: E402
from scan_compliance import CHAPTER_HEADING_RE, CHAPTER_SEP, chapter_bodies, novel_minor_redlines  # noqa: E402
from compliance_rules import (  # noqa: E402
    detect_author_desc_in_thoughts,
    load_compliance_map,
    scan_text_compliance,
    verify_quotes_preserved,
)

SCREENPLAY_LEAK_RE = re.compile(r'^(场景：|人物：|环境信息：|人物/站位：|人物状态：|关键物品：|▲|_::~RECORD::~_|_::~OUTPUT_START::~_)')
MECHANICAL_SYS_RE = re.compile(r'(冰冷的?机械音|机械提示音|电子合成音|脑海(?:里|中)(?:突然)?响起.*提示音)')
MUTED_DANMAKU_RE = re.compile(r'(弹幕(?:瞬间)?刷屏[：:]?\s*【|评论区(?:显示)?[：:]?\s*【)')
OMNISCIENT_SUMMARY_RE = re.compile(
    r'(经过一番(?:商议|解释|交流|激战|讨论|交手|厮杀|寒暄|打听|讨价还价)'
    r'|商量过后|商议妥当|解释了(?:事情经过|原因|来龙去脉)'
    r'|(?:大战|激战|交手|缠斗)了?(?:一番|数合|数招|十余招|数十招|数十回合)'
    r'|战作一团|打得难解难分|刀光剑影交错'
    r'|(?:寒暄|闲聊|客套|叮嘱|交代|安慰|叙旧)了(?:几句|一番|一阵)'
    r'|讨价还价一番|打听了(?:一番|清楚)|简单吃过.{0,6}后|收拾妥当后|安顿好一切'
    r'|众人面面相觑|关系迅速(?:升温|拉近)|时间很快过去|毕竟两世为人)'
)
OUTFIT_FABRICATION_RE = re.compile(
    r'(身穿一袭|穿着一(?:件|身)(?:黑色|白色|红色|蓝色|灰色|碎花|真丝|定制)|一袭(?:白衣|黑衣|红裙|长衫|青衫)|西装革履)'
)


def split_raw_chapters(raw_text: str) -> list[str]:
    return [body for _, _, body in chapter_bodies(raw_text)]


def validate_stage1(refined_text: str, source_text: str | None = None, compliance_data: dict | None = None) -> dict:
    errors: list[dict] = []
    warnings: list[dict] = []

    def fail(line: int, code: str, message: str) -> None:
        errors.append({'line': line, 'code': code, 'message': message})

    def warn(line: int, code: str, message: str) -> None:
        warnings.append({'line': line, 'code': code, 'message': message})

    refined_text = refined_text.removeprefix('\ufeff')
    lines = refined_text.splitlines()
    if not lines or not refined_text.strip():
        fail(1, 'empty_file', '精修稿内容为空')
        partial = scan_text_compliance(refined_text, compliance_data)
        return {'ok': False, 'story_review': review_chapters(refined_text), 'wording_review': partial['wording_review'], 'errors': errors, 'warnings': warnings}

    # 校验每个边界后再统计字数。过滤空字符串会隐藏首尾空章、连续分隔及全稿只剩分隔的情况。
    has_body = False
    for line_no, line in enumerate(lines, 1):
        if CHAPTER_SEP in line:
            if line.strip() != CHAPTER_SEP:
                fail(line_no, 'inline_chapter_separator', f'{CHAPTER_SEP} 必须单独成行')
            elif not has_body:
                fail(line_no, 'empty_chapter', '章节分隔符前缺少正文')
            has_body = False
        elif line.strip() and not CHAPTER_HEADING_RE.match(line):
            has_body = True
    if not has_body:
        fail(len(lines), 'empty_chapter', '末章缺少正文')

    # 1. Check leaked screenplay symbols, mechanical system voice, muted danmaku walls, omniscient summaries, wall-of-text
    for line_no, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped == CHAPTER_SEP:
            continue
        if SCREENPLAY_LEAK_RE.match(stripped):
            fail(line_no, 'stage2_symbol_leak', '第一阶段只输出精修小说正文，严禁混入第二阶段剧本表头或▲符号')
        if MECHANICAL_SYS_RE.search(stripped):
            fail(line_no, 'mechanical_system', '禁止写“脑海响起机械音/电子音”，须改为悬浮多动作多表情“系统精灵”现身开口')
        if MUTED_DANMAKU_RE.search(stripped):
            fail(line_no, 'muted_danmaku_wall', '禁止将弹幕/评论写成静音【】文字框，须切出场外真实场景由具名人物看手机念出')
        m_sum = OMNISCIENT_SUMMARY_RE.search(stripped)
        if m_sum:
            warn(line_no, 'omniscient_summary', f'疑似残留作者上帝视角概括词“{m_sum.group(1)}”，请拆解为具体动作与现场短对白')
        m_cloth = OUTFIT_FABRICATION_RE.search(stripped)
        if m_cloth:
            warn(line_no, 'outfit_fabrication_check', f'检测到服装外观描写“{m_cloth.group(1)}”，确认是否为原文既有剧情必需，严禁主动编造服装款式颜色')
        if len(stripped) > 200:
            warn(line_no, 'wall_of_text', f'单段长度达 {len(stripped)} 字，超过快节奏网文 1—3 行呼吸感上限，建议拆段')

    # 2. Compliance scan on refined text (must have ZERO residual real geo names, aliases, profanity)
    scan_res = scan_text_compliance(refined_text, compliance_data)
    for term, hit_lines in scan_res['geo_hits'].items():
        fail(hit_lines[0], 'residual_real_geo', f'精修稿残留现实地名或未替换原名“{term}”（行 {hit_lines}）')
    for term, hit_lines in scan_res['alias_hits'].items():
        fail(hit_lines[0], 'residual_real_alias', f'精修稿残留现实品牌/平台别名“{term}”（行 {hit_lines}）')
    for term, hit_lines in scan_res['profanity_hits'].items():
        fail(hit_lines[0], 'residual_profanity', f'精修稿残留纯粹脏话“{term}”（行 {hit_lines}），须净化为干净狠话或物理动作')
    for term, hit_lines in scan_res.get('sensitive_gaze_hits', {}).items():
        fail(hit_lines[0], 'forbidden_sensitive_gaze_or_attire', f'精修稿严禁残留易诱发敏感部位性化凝视、哺乳特写或低俗贴身着装的词：“{term}”（行 {hit_lines}）')
    for mv in novel_minor_redlines(refined_text, compliance_data or {}):
        fail(mv['line'], 'copyright_minor_redline', mv['message'])
    for issue in scan_res['mapping_issues']:
        fail(1, 'mapping_rare_or_real', issue['issue'])

    # 3. Source comparison: quote preservation + chapter count + anti-shrinkage check
    chapter_stats: list[dict] = []
    if source_text is not None and not source_text.strip():
        fail(1, 'empty_source', '原文为空，无法比对')
    elif source_text:
        missing_quotes = verify_quotes_preserved(source_text, refined_text, compliance_data)
        for mq in missing_quotes[:15]:
            short = mq.get('short_cues')
            note = (f'短句“{"、".join(short)}”未单独匹配，请核对肯否、语气和人物立场。'
                    if short else '允许顺口改写，请核对核心信息与数值。')
            warn(
                mq['source_line'],
                'source_quote_rephrased_check',
                f'原文第 {mq["source_line"]} 行“{mq["expected_quote"][:45]}”未完整匹配。{note}',
            )

        # Check Stage 1 explicit OS quotes to ensure author descriptions were NOT stuffed into fake OS
        s1_thoughts: list[tuple[int, str, str]] = []
        s1_os_re = re.compile(r'([^\s，,。：“"”]{1,12})(?:心中暗想|心中暗道|心里暗想|心头暗道|暗想|暗道)[：:]?[“"]([^”"\n]+)[”"]')
        for lno, ln in enumerate(lines, 1):
            for m_os in s1_os_re.finditer(ln):
                s1_thoughts.append((lno, m_os.group(1), m_os.group(2)))
        for v in detect_author_desc_in_thoughts(source_text, s1_thoughts, compliance_data)[:15]:
            warn(
                v['line'],
                'thought_vs_narration_check',
                f'“{v["speaker"]}”心声与原文叙述片段（“{v["matched_author_desc"]}”）较接近；若属合理推理/判断/计划可保留，若为百科科普建议外化',
            )

        src_chaps = split_raw_chapters(source_text)
        ref_chaps = [c.strip() for c in refined_text.split(CHAPTER_SEP)]
        if len(ref_chaps) != len(src_chaps):
            fail(
                1,
                'chapter_separator_mismatch',
                f'源文识别出 {len(src_chaps)} 章，但精修稿按 {CHAPTER_SEP} 切分得到 {len(ref_chaps)} 章；多章合并精修必须在每两章交界处单独成行输出 {CHAPTER_SEP}',
            )
        else:
            ratios: list[float] = []
            for idx, (sc, rc) in enumerate(zip(src_chaps, ref_chaps), 1):
                s_len = max(1, len(re.sub(r'\s+', '', sc)))
                r_len = len(re.sub(r'\s+', '', rc))
                ratio = round(r_len / s_len, 3)
                ratios.append(ratio)
                chapter_stats.append({'chapter': idx, 'source_chars': s_len, 'refined_chars': r_len, 'ratio': ratio})
                if ratio < 0.40:
                    fail(1, 'chapter_shrinkage', f'第 {idx} 章精修字数仅为源文的 {ratio*100:.1f}%（低于 40% 防漏事件红线），请核查是否漏掉了情节事件！')
                elif ratio > 2.30:
                    warn(1, 'chapter_bloated', f'第 {idx} 章精修字数为源文的 {ratio*100:.1f}%，检查是否除正常打斗/日常细节对白扩写外混入了无关支线')
            if len(ratios) >= 2 and ratios[-1] < ratios[0] - 0.22:
                warn(1, 'second_half_decay', f'末章精修丰满度（{ratios[-1]*100:.1f}%）明显低于首章（{ratios[0]*100:.1f}%），请检查后半程是否发生加速概括！')

    return {
        'ok': not errors,
        'story_review': review_chapters(refined_text),
        'wording_review': scan_res['wording_review'],
        'chapter_stats': chapter_stats,
        'errors': errors,
        'warnings': warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('refined_file', type=Path, help='第一阶段精修小说正文 txt/md')
    parser.add_argument('--source', type=Path, default=None, help='原始小说正文 txt/md（用于核对核心对白留存与各章防缩水）')
    parser.add_argument('--compliance', type=Path, default=None, help='已确认的 01_合规与现实别名映射表.json')
    args = parser.parse_args()

    try:
        refined_text = args.refined_file.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        parser.error(f'无法读取精修稿：{exc}')
    try:
        source_text = args.source.read_text(encoding='utf-8-sig') if args.source is not None else None
    except (OSError, UnicodeError) as exc:
        parser.error(f'无法读取 --source 指定的原文：{exc}')
    try:
        compliance_data = load_compliance_map(args.compliance)
    except (OSError, ValueError) as exc:
        parser.error(f'无法读取 --compliance 指定的映射表 {args.compliance}：{exc}')

    result = validate_stage1(refined_text, source_text=source_text, compliance_data=compliance_data)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__ == '__main__':
    main()
