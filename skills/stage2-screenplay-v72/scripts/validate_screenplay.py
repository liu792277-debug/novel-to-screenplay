#!/usr/bin/env python3
"""V72 Ultimate Screenplay Validator (2-Line All-in-One Header Edition):
Validates 2-line header (场景：【内/外 标准名｜季节｜时段｜天气光线】 + 人物：【...】), global scene-name consistency,
V69 transitions/flashbacks, individual speaker enforcement, ZMMJ anti-silent-streak, compliance, and quote fidelity.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compliance_rules import (  # noqa: E402
    detect_author_desc_in_thoughts,
    load_compliance_map,
    scan_minor_context_redlines,
    scan_text_compliance,
    verify_quotes_preserved,
)

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
HEADERS = ('场景：', '人物：')
DEPRECATED_HEADERS = ('环境信息：', '人物/站位：', '人物状态：', '关键物品：')
VALID_SEASONS = {'春', '夏', '秋', '冬', '春季', '夏季', '秋季', '冬季', '季节未知'}

DIALOGUE = re.compile(r'^([^▲\s（）：:]+)（([^（）\n]+)）：[“"](.+)[”"]$')
PARTICIPANT = re.compile(r'(?:^|[；;、，,])\s*([^\s（）：:；;、，,]+)(?:（([^（）]+)）)?')
ACTION_CROWD_WORD_RE = re.compile(r'[\u4e00-\u9fff]{2,8}群像')
STANDALONE = re.compile(r'^画面文字【([^【】\n]+)】。$')
STUB = re.compile(r'^(同上|同前|延续|不变|略|见上一条)[。！!]?\s*$')
LAZY_CONTINUATION_RE = re.compile(r'(承接上一(?:分镜|条|场)|原场相关物品|不重置人物进场)')
FUTURE_MOVE_IN_HEADER_RE = re.compile(r'(随后走向|随后走到|随后进入|随后下车|随后离开|稍后走到)')
REVERSE_STATE_POLLUTION_RE = re.compile(r'(泥已洗掉|血已擦净|伤已好|无伤|未受伤|急性不适缓解|双手空着)')
MICRO_ZONE_SUFFIX_RE = re.compile(r'(高台侧边|高台|长椅旁|小桌旁|餐桌旁|沙发前|沙发旁|门口内侧|门边|角落|一侧|侧边|桌边|床边)$')
SNOW_STATE_RE = re.compile(r'(雪|冰封|霜雪)')
CROSS_SEASON_CARD_RE = re.compile(r'(月后|年后|春|夏|秋|冬|次年|开春|入冬|入秋|盛夏|积雪消融)')

WARN_BODY_LINES = 20
WARN_VOICED_CHARS = 165

BARE_GENERIC_SPEAKERS = {
    '路人', '行人', '男人', '女人', '男子', '女子', '众人', '大家', '全员', '群演', '群众',
    '网友', '水友', '粉丝', '观众', '村民', '弟子', '学生', '同学', '店员', '食客', '室友', '同事',
    '路人甲', '路人乙', '路人丙', '网友甲', '网友乙', '网友丙', '观众甲', '观众乙',
}
GROUP_SPEAKER_RE = re.compile(r'(群像|群体|·成员|成员[0-9一二三四五六七八九十]+$)')
CARD_SUMMARY_RE = re.compile(
    r'(商议后|商量后|解释后|交流后|激战后|战斗结束|合作达成|成功拿下|问题解决|一番.+后'
    r'|卖断货|售罄|开业日|开张日|简朴送别|送别.{0,4}(?:后|次日)|安详辞世|辞世|去世|离世'
    r'|团圆宴|庆功宴|庆典|进城小住|小住|熄去|大胜|落幕|散场|大婚|葬礼)'
)
PAREN_ACTION_RE = re.compile(
    r'(走到|走上前|递给|掏出|踹翻|冲向|跑向)'
)
ACTION_SUMMARY_RE = re.compile(
    r'(经过一番(?:商议|解释|交流|讨论|激战|交手|厮杀|寒暄|打听|讨价还价)'
    r'|商量过后|商议妥当|解释了(?:事情经过|原因|来龙去脉)|达成一致|合作成功敲定'
    r'|(?:大战|激战|交手|缠斗)了?(?:一番|数合|数招|十余招|数十招|数十回合)'
    r'|战作一团|打得难解难分|刀光剑影交错'
    r'|(?:寒暄|闲聊|客套|叮嘱|交代|安慰|叙旧)了(?:几句|一番|一阵)'
    r'|讨价还价一番|打听了(?:一番|清楚)|简单吃过.{0,6}后|收拾妥当后|安顿好一切'
    r'|脑海(?:里|中)(?:涌入记忆|浮现出)|心中(?:暗想|明白|决定|盘算)|意识到自己|时间很快过去|几天忙碌过后)'
)
LITERARY_OR_SLOWMO_RE = re.compile(
    r'(笑容像.+春风|仿佛时间凝固|时间仿佛静止|如同被收割|久久没有落下|久久未落|在空中缓慢旋转|气氛变得微妙起来|整间.+的气氛都变了)'
)
HIDDEN_DASH_THOUGHT_RE = re.compile(
    r'——.*(从来没见过|以前.*从没|原本计划|这意味着|不是.*而是|他知道.+需要|心里清楚|从未正眼)'
)
OUTFIT_FABRICATION_RE = re.compile(
    r'(身穿一袭|穿着一(?:件|身)(?:黑色|白色|红色|蓝色|灰色|碎花|真丝|定制)|一袭(?:白衣|黑衣|红裙|长衫|青衫)|西装革履)'
)
SYS_CLOTHING_RE = re.compile(r'(衣袖|衣角|衣摆|衣领|长袍|衣衫|裙摆|外套|西装)')
COLD_START_VAGUE_RE = re.compile(r'(那件事|那个东西|按刚才说的|之前说的那个|他交代的事)')
SUBJECTLESS_ACTION_RE = re.compile(r'^(继续|接着|依然|还是|随后|然后)(看着|听着|站在|坐着|走着|等着|沉默|不动)[。！!]?$')


def validate(
    text: str,
    source_text: str | None = None,
    compliance_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    neutral_performances: dict[str, list[int]] = {}
    seen_scene_bases: dict[str, int] = {}
    lines = text.removeprefix('\ufeff').splitlines()

    def fail(line: int, code: str, message: str) -> None:
        errors.append({'line': line, 'code': code, 'message': message})

    def warn(line: int, code: str, message: str) -> None:
        warnings.append({'line': line, 'code': code, 'message': message})

    if not lines or lines[0] != START:
        fail(1, 'start', f'首行必须是 {START}；仅传入正式剧本正文文件')
    if not lines or lines[-1] != END:
        fail(len(lines) or 1, 'end', f'末行必须是 {END}')
    if lines.count(START) != 1 or lines.count(END) != 1:
        fail(1, 'boundary_count', 'OUTPUT 边界各需且仅需出现一次')
    if errors:
        return {'ok': False, 'records': 0, 'cards': 0, 'errors': errors, 'warnings': warnings}

    groups: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    for number, line in enumerate(lines[1:-1], 2):
        if line == SEP:
            groups.append(current)
            current = []
        else:
            current.append((number, line))
    groups.append(current)

    def is_scene(rows: list[tuple[int, str]]) -> bool:
        return len(rows) > len(HEADERS) and all(
            rows[i][1].startswith(prefix) for i, prefix in enumerate(HEADERS)
        )

    cards = 0
    scene_index = 0
    scene_dialogue_counts: list[int] = []
    all_thought_entries: list[tuple[int, str, str]] = []
    last_timeline_season: str | None = None
    snow_active_scenes: set[str] = set()
    saw_season_jump_card = False

    for group_index, group in enumerate(groups):
        standalone_rows = [
            (i, number, line) for i, (number, line) in enumerate(group) if STANDALONE.fullmatch(line)
        ]
        # Case A: Independent double-RECORD transition / flashback card
        if len(group) == 1 and STANDALONE.fullmatch(group[0][1]):
            cards += 1
            card_line_no, card_line = group[0]
            card_content = STANDALONE.fullmatch(card_line).group(1)  # type: ignore[union-attr]
            previous = groups[group_index - 1] if group_index > 0 else []
            following = groups[group_index + 1] if group_index < len(groups) - 1 else []
            if not is_scene(previous) or not is_scene(following):
                fail(card_line_no, 'standalone_neighbors', '独立画面文字必须位于两个完整两行表头剧情RECORD之间，不能在首尾或连续出现')
            if CARD_SUMMARY_RE.search(card_content):
                fail(card_line_no, 'card_plot_summary', f'转场抬头只准写时间和空间（及闪回标识），严禁写具体事件、活动名或剧情结果，请将事件直接写成剧情：【{card_content}】')
            if '闪回' not in card_content and '回到现实' not in card_content and CROSS_SEASON_CARD_RE.search(card_content):
                saw_season_jump_card = True
                snow_active_scenes.clear()
            continue

        if standalone_rows:
            fail(standalone_rows[0][1], 'standalone_position', '画面文字必须独占前后各一个 _::~RECORD::~_ 的单行区块，严禁放在场景正文中')
        if not group:
            fail(1, 'empty_record', '分隔符两侧必须为完整 RECORD 或独立画面文字区块')
            continue

        scene_index += 1
        for number, line in group:
            if not line.strip():
                fail(number, 'blank_line', '剧本全文行间严禁出现空行')
            elif line != line.strip():
                fail(number, 'whitespace', '行首尾不能有多余空白字符')
            if line.startswith(DEPRECATED_HEADERS):
                fail(number, 'deprecated_header_line', f'V72 已精简为【场景：+ 人物：】两行清爽表头，请删除旧版冗余行：“{line.split("：")[0]}：”')

        # Check 2-line header: 场景： + 人物：
        for i, prefix in enumerate(HEADERS):
            if i >= len(group) or not group[i][1].startswith(prefix):
                fail(group[min(i, len(group) - 1)][0], 'header_order', f'两行表头必须完整且严格按顺序：{prefix}（同地拆场后也必须重写完整两行表头）')
            else:
                val = group[i][1][len(prefix):].strip().removeprefix('【').removesuffix('】').strip()
                if not val or STUB.fullmatch(val):
                    fail(group[i][0], 'header_value', f'{prefix} 必须完整填写本场第 0 秒最新内容，严禁留空或写“同上/略”')
                elif LAZY_CONTINUATION_RE.search(val):
                    fail(group[i][0], 'lazy_continuation_header', f'{prefix} 严禁使用“承接上一分镜”等机器占位语，必须直接写出当前实态')

        # Validate Line 1: 场景：【内/外 全局唯一标准场景名｜季节｜时段｜天气或光线】
        if len(group) > 0 and group[0][1].startswith(HEADERS[0]):
            sc_no, sc_line = group[0]
            sc_raw = sc_line[len(HEADERS[0]):].strip().removeprefix('【').removesuffix('】').strip()
            slots = [s.strip() for s in re.split(r'[｜|]', sc_raw) if s.strip()]
            if len(slots) < 4:
                fail(
                    sc_no,
                    'scene_header_slots',
                    f'场景栏须按四格填写：场景：【内/外 标准场景名｜季节（春/夏/秋/冬）｜时段｜天气或室内光线】，当前为：【{sc_raw}】',
                )
            else:
                loc_slot, season_slot = slots[0], slots[1]
                if loc_slot.startswith('内外') or not (loc_slot.startswith('内 ') or loc_slot.startswith('外 ')):
                    fail(sc_no, 'scene_int_ext_prefix', f'场景第1格须以“内 ”或“外 ”加空格开头（严禁写“内外”）：当前为“{loc_slot}”')
                clean_loc = re.sub(r'^(?:内外|内|外)\s+', '', loc_slot).replace('（闪回）', '').strip()
                if len(re.findall(r'[\u4e00-\u9fff]', clean_loc)) < 4:
                    warn(sc_no, 'scene_name_too_short', f'标准场景名“{clean_loc}”不足四个汉字，建议写明具体建筑/空间名称')
                if season_slot not in VALID_SEASONS:
                    fail(sc_no, 'invalid_season', f'场景第2格【季节】只能填 春/夏/秋/冬（或 季节未知），严禁漏写或填“{season_slot}”')
                seen_scene_bases.setdefault(clean_loc, sc_no)

                is_flashback = '（闪回）' in loc_slot or '(闪回)' in loc_slot
                season_norm = season_slot.replace('季', '')
                if not is_flashback and season_norm in {'春', '夏', '秋', '冬'}:
                    if last_timeline_season and season_norm != last_timeline_season and not saw_season_jump_card:
                        fail(
                            sc_no,
                            'season_flip_flop',
                            f'连续时间线内季节从“{last_timeline_season}”无故突变为“{season_norm}”（未见跨季转场卡），会导致外景植被冷暖穿帮！',
                        )
                    last_timeline_season = season_norm
                    saw_season_jump_card = False
                    if SNOW_STATE_RE.search(sc_raw):
                        snow_active_scenes.add(clean_loc)
                    elif clean_loc in snow_active_scenes and season_norm == '冬':
                        fail(
                            sc_no,
                            'persistent_snow_dropped',
                            f'场景“{clean_loc}”前场已有下雪/积雪，本场雪停后仍处冬季却漏写持续地表/窗外积雪状态（如“雪后初晴，地面与屋顶积雪未化”），会导致画面突变为无雪绿景！',
                        )

        # Validate Line 2: 人物：【独立角色全称、某背景群像（若干名，仅背景无对白）】
        participants: dict[str, str] = {}
        crowd_assets: set[str] = set()
        if len(group) > 1 and group[1][1].startswith(HEADERS[1]):
            part_no, part_line = group[1]
            part_text = part_line[len(HEADERS[1]):].strip().removeprefix('【').removesuffix('】').strip()
            if FUTURE_MOVE_IN_HEADER_RE.search(part_text):
                warn(part_no, 'future_move_in_header', '人物栏只写第 0 秒定格位置，建议删去“随后走向…”并将移动过程放入正文 ▲ 行')
            m_rev = REVERSE_STATE_POLLUTION_RE.search(part_text)
            if m_rev:
                fail(part_no, 'reverse_pollution_in_person_state', f'人物栏禁止写“{m_rev.group(1)}”等反向污染词或抽象医学词，常态不写，有差异只写正向可见外观')

            # Support both clean bare names separated by 、/； (e.g. 角色A、角色B、某背景群像（十名，仅背景无对白）)
            # and legacy parenthesized blocking descriptions.
            raw_tokens = re.split(r'[；;、](?![^（]*）)', part_text)
            for tok in raw_tokens:
                tok = tok.strip()
                if not tok:
                    continue
                m_tok = re.fullmatch(r'([^\s（）：:；;、，,]+)(?:（([^（）]+)）)?', tok)
                if not m_tok:
                    continue
                p_name = m_tok.group(1).strip()
                p_desc = (m_tok.group(2) or '').strip()
                participants[p_name] = p_desc
                if '群像' in p_name or '群体' in p_name or '仅背景' in p_desc or '无对白' in p_desc:
                    crowd_assets.add(p_name)
                if re.search(r'成员[1-9]', p_desc):
                    fail(
                        part_no,
                        'deprecated_group_member_speaker',
                        f'严禁在群体内编号“成员1/成员2”分配台词（{p_name}）：有对白角色必须拆出作为独立人物登记！',
                    )
            if not participants:
                fail(part_no, 'participants_format', '人物栏须填写本场出场标准名（顿号清爽罗列，群像或特殊形态可附简短括号）；无人场写“无”')

        if len(group) <= len(HEADERS):
            fail(group[-1][0], 'empty_body', '剧情 RECORD 缺少正文内容')
            continue

        # Body scan
        last_action_line: int | None = None
        consecutive_actions = 0
        scene_dialogues = 0
        scene_voiced_chars = 0
        scene_body_lines = 0
        first_body_line_no = group[len(HEADERS)][0]
        has_live_bystanders = len([p for p in participants if p not in ('系统精灵', '系统', '无') and '仅声音' not in participants[p]]) >= 2

        for number, line in group:
            if '画面浮现转场文字' in line or (line.startswith('▲') and '画面文字【' in line):
                fail(number, 'inline_transition', '定位字幕必须改为双 RECORD 独立区块，不能并入 ▲ 动作行')
            m_outfit = OUTFIT_FABRICATION_RE.search(line)
            if m_outfit:
                warn(number, 'outfit_fabrication_check', f'检测到服装款式/颜色描写“{m_outfit.group(1)}”，请确认是否违反全角色服装外观禁写保护规则')

        for number, line in group[len(HEADERS):]:
            if not line.strip():
                continue
            scene_body_lines += 1
            if line.startswith(HEADERS) or line.startswith(DEPRECATED_HEADERS):
                fail(number, 'header_in_body', '正文中出现额外表头，禁止一镜塞两地，请插入 _::~RECORD::~_ 分隔符')
                continue

            if line.startswith('▲'):
                consecutive_actions += 1
                if consecutive_actions >= 10:
                    warn(
                        number,
                        'silent_action_streak',
                        f'已连续出现 {consecutive_actions} 行纯 ▲ 画面（允许根据画面节奏纯动作连续推进，仅提醒确认此处是否需要穿插声音节拍）',
                    )
                body = line[1:].strip()
                if not body:
                    fail(number, 'empty_action', '▲ 后缺少具体画面动作内容')
                    continue
                if SUBJECTLESS_ACTION_RE.fullmatch(body):
                    fail(number, 'subjectless_vague_action', f'▲ 动作行缺少明确主语与动作对象：“{body}”，须写清具体人物标准名与动作落点')
                speech_in_action = any(
                    re.match(re.escape(name) + r'(?:（[^（）]*）)?：[“"]', body)
                    or (body.startswith(name) and re.search(r'(?:说|问|答|喊|叫|道)[：:][“"]', body))
                    for name in participants
                )
                if DIALOGUE.fullmatch(body) or speech_in_action:
                    fail(number, 'dialogue_in_triangle', '对白前严禁加 ▲，且对白与动作必须严格分行')
                    continue
                m_sum = ACTION_SUMMARY_RE.search(body)
                if m_sum:
                    fail(number, 'author_summary_in_action', f'▲ 动作行严禁出现作者概括或无形心理总结：“{m_sum.group(1)}”')
                m_lit = LITERARY_OR_SLOWMO_RE.search(body)
                if m_lit:
                    fail(number, 'literary_or_slowmo_in_action', f'▲ 动作行严禁文学比喻、抽象气氛或慢镜头废话：“{m_lit.group(1)}”')
                m_dash = HIDDEN_DASH_THOUGHT_RE.search(body)
                if m_dash:
                    fail(number, 'hidden_nonvisual_after_dash', '▲ 动作行破折号后严禁夹带心理判断、过往历史对比或动机解释，请改为台词或心声')
                if ('系统精灵' in body or '系统' in body) and SYS_CLOTHING_RE.search(body):
                    fail(number, 'system_clothing_forbidden', '系统精灵严禁出现任何衣服/袍袖相关描写')
                m_acrowd = ACTION_CROWD_WORD_RE.search(body)
                if m_acrowd:
                    warn(number, 'crowd_word_in_action', f'▲ 正文画面中出现生硬资产后缀“{m_acrowd.group(0)}”，建议改为自然表述（如去掉“群像”二字），资产全名仅保留在人物表头')
                if not STUB.fullmatch(body):
                    last_action_line = number
                continue

            consecutive_actions = 0
            match = DIALOGUE.fullmatch(line)
            if not match:
                fail(number, 'body_format', '非对白正文必须加 ▲；所有人物与系统精灵对白须符合：标准名（状态/表情，语气）：“对白”')
                continue

            name, performance, words = match.groups()
            scene_dialogues += 1
            scene_voiced_chars += len(re.findall(r'[\u4e00-\u9fff0-9A-Za-z]', words))

            if name in BARE_GENERIC_SPEAKERS or GROUP_SPEAKER_RE.search(name) or name in crowd_assets:
                fail(
                    number,
                    'speaking_character_must_be_individual',
                    f'有对白人物必须赋予唯一独立标准名单独建档，严禁使用背景群像、群体成员或裸泛称发声：“{name}”',
                )
            elif name not in participants and not any(len(name) >= 2 and p.endswith(name) for p in participants):
                fail(number, 'unlisted_speaker', f'说话者“{name}”未以完全相同的标准名登记在本场【人物：】栏中')

            normalized_perf = re.sub(r'\s+', '', performance).replace(',', '，')
            if normalized_perf in ('神情自然，平稳地说', '神情平静，平稳地说'):
                neutral_performances.setdefault(normalized_perf, []).append(number)

            fields = [p.strip() for p in re.split(r'[，,；;＋+]', performance) if p.strip()]
            is_special_channel = bool(fields) and fields[0].casefold() in ('心声', '内心独白', 'os', '电话', '画外音', '群消息配音')
            if not fields:
                fail(number, 'performance_fields', '对白括号不能为空，须写出精炼可表演的神态或语气（如“怒声呵斥”“脸色骤变”“手臂发颤，惊怒”）')
            elif is_special_channel and len(fields) < 2:
                fail(number, 'performance_fields', f'特殊发声通道括号须包含【通道，语气】两项（以逗号分隔）：当前为“（{performance}）”')

            m_pact = PAREN_ACTION_RE.search(performance)
            if m_pact:
                warn(number, 'action_in_parentheses', f'对白括号内含跨空间过程动作“{m_pact.group(1)}”，建议将独立走位/交接动作拆为 ▲ 画面行')

            if len(fields) >= 2 and len(fields[0]) >= 2 and fields[0][:2] == fields[1][:2]:
                warn(number, 'synonym_stacking', f'对白括号疑似同义叠加：“（{performance}）”，建议让表情状态与说话语气承担不同信息')

            if name in ('系统精灵', '系统'):
                if '机械' in performance or '电子' in performance or '仅宿主可见' in performance:
                    fail(number, 'system_sprite_tag_error', f'系统精灵须按灵动角色表演，括号内禁止写机械/电子音或仅宿主可见：“（{performance}）”')

            is_thought = bool(fields) and fields[0].casefold() in ('心声', '内心独白', 'os')
            if is_thought:
                all_thought_entries.append((number, name, words))
                if last_action_line != number - 1:
                    fail(number, 'thought_action', '每条心声的正上一行必须有具体的 ▲ 触发动作或现场变化画面')
                if source_text is None and len(re.findall(r'[\u4e00-\u9fff0-9A-Za-z]', words)) > 65:
                    warn(
                        number,
                        'check_author_desc_in_thought',
                        f'单条心声达 {len(words)} 字，请核查是否误将原文【作者描述词/旁白设定】套入了心声（传入 --source 原文可自动精准比对拦截）',
                    )

            if not is_thought and name not in ('系统精灵', '系统') and has_live_bystanders and ('系统' in participants or '系统精灵' in participants):
                if re.search(r'(系统|统子)', words):
                    warn(number, 'bystander_system_leak', f'本场有其他现场人物在场，“{name}”直接开口提及“系统/统子”有穿帮风险，请确认是否应改为（心声，…）')

            if scene_dialogues == 1 and len(words) <= 20 and COLD_START_VAGUE_RE.search(words):
                warn(number, 'cold_start_vague_pronoun', f'场首第一句台词出现指代不明词“{words}”，单看切片的观众易懵圈，建议点明具体争端标的')

            if not words.strip():
                fail(number, 'empty_dialogue', '对白内容不能为空')

        if scene_voiced_chars > WARN_VOICED_CHARS or scene_body_lines > WARN_BODY_LINES:
            warn(
                first_body_line_no,
                'record_split_suggestion',
                f'第 {scene_index} 条剧情 RECORD 偏长（正文 {scene_body_lines} 行 / 发声 {scene_voiced_chars} 字），可运行 smart_split_records.py 或在自然气口切分。',
            )

        scene_dialogue_counts.append(scene_dialogues)

    # Global Scene Name Consistency Audit: detect micro-zone suffix splitting (e.g. 某学校操场 vs 某学校操场高台)
    scene_names_list = sorted(seen_scene_bases.keys(), key=len)
    for idx_a, base_a in enumerate(scene_names_list):
        for base_b in scene_names_list[idx_a + 1 :]:
            if base_b.startswith(base_a):
                tail = base_b[len(base_a) :]
                if MICRO_ZONE_SUFFIX_RE.search(tail):
                    warn(
                        seen_scene_bases[base_b],
                        'scene_name_fragmentation',
                        f'全局场景一致性预警：“{base_b}”疑似在标准场景“{base_a}”后添加了局部微区域后缀“{tail}”；同一连续空间请统一锁死为“{base_a}”，局部位置写入人物括号内！',
                    )

    for performance, rows in neutral_performances.items():
        if len(rows) > 1:
            warnings.append({
                'line': rows[0],
                'code': 'performance_review',
                'lines': rows,
                'message': f'重复套用常态标注“{performance}”（行 {rows}）；请结合当句交锋目的改为具体表情与语气',
            })

    # Compliance zero-residue check across entire screenplay
    scan_res = scan_text_compliance(text, compliance_data)
    for term, hit_lines in scan_res['geo_hits'].items():
        fail(hit_lines[0], 'residual_real_geo', f'剧本残留现实地名或未替换原名“{term}”（行 {hit_lines}）')
    for term, hit_lines in scan_res['alias_hits'].items():
        fail(hit_lines[0], 'residual_real_alias', f'剧本残留现实品牌/平台别名“{term}”（行 {hit_lines}）')
    for term, hit_lines in scan_res['profanity_hits'].items():
        fail(hit_lines[0], 'residual_profanity', f'剧本残留纯粹脏话“{term}”（行 {hit_lines}）')
    for term, hit_lines in scan_res.get('sensitive_visual_hits', {}).items():
        fail(hit_lines[0], 'forbidden_sensitive_visual_badge', f'表头或▲视觉画面中严禁出现军警政治识别元素、五角星或国旗图案：“{term}”（行 {hit_lines}），须做无标识中性化处理')
    for term, hit_lines in scan_res.get('sensitive_gaze_hits', {}).items():
        fail(hit_lines[0], 'forbidden_sensitive_gaze_or_attire', f'剧本严禁出现易诱发敏感部位性化凝视、哺乳特写或低俗贴身着装的词：“{term}”（行 {hit_lines}），请经用户确认后改为合规动作或器物')
    whitelist_set = set((compliance_data or {}).get('whitelist_terms', []))
    for group in groups:
        for mv in scan_minor_context_redlines(group, whitelist_set):
            fail(mv['line'], 'copyright_minor_redline', mv['message'])
    for issue in scan_res['mapping_issues']:
        fail(1, 'mapping_rare_or_real', issue['issue'])

    if source_text:
        missing_quotes = verify_quotes_preserved(source_text, text, compliance_data)
        for mq in missing_quotes[:15]:
            warn(
                mq['source_line'],
                'source_quote_rephrased_check',
                f'源文第 {mq["source_line"]} 行对白已改写或精简（核心信息保留且允许优化措辞，请人工核对关键数值/设定未丢失）：“{mq["expected_quote"][:45]}”',
            )
        for v in detect_author_desc_in_thoughts(source_text, all_thought_entries, compliance_data)[:20]:
            warn(
                v['line'],
                'thought_vs_narration_check',
                f'检测到“{v["speaker"]}”心声与源文叙述相似（“{v["matched_author_desc"]}”）：若属必要推理/判断/计划可保留，若属纯设定百科旁白建议外化为画面或对白',
            )

    return {
        'ok': not errors,
        'records': scene_index,
        'cards': cards,
        'unique_scenes': len(seen_scene_bases),
        'total_dialogues': sum(scene_dialogue_counts),
        'errors': errors,
        'warnings': warnings,
        'scope': 'V72两行清爽表头、全局场景一致性、独立发声角色红线、系统精灵规范、现实名/五角星合规与核心对白信息留存校验',
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path, help='UTF-8 漫剧剧本正文 txt/md（仅包含一个 OUTPUT 块）')
    parser.add_argument('--source', type=Path, default=None, help='可选：第一阶段精修稿或源文路径，用于100%%对白防漏核验')
    parser.add_argument('--compliance', type=Path, default=None, help='可选：已确认的 01_合规与现实别名映射表.json')
    args = parser.parse_args()

    try:
        script_text = args.file.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        parser.exit(2, f'无法读取剧本稿件：{exc}\n')

    source_text = args.source.read_text(encoding='utf-8-sig') if args.source and args.source.exists() else None
    compliance_data = load_compliance_map(args.compliance)

    result = validate(script_text, source_text=source_text, compliance_data=compliance_data)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__ == '__main__':
    main()
