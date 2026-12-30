#!/usr/bin/env python3
"""漫剧剧本校验。自动识别五项或两行表头，检查转场、独立发声、心声触发与合规。
动作、台词节奏及原句比对只做提示，不代替剧情与信息保真审读。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from continuity_review import FLASH, Continuity, split_location  # noqa: E402
from story_review import review_scenes  # noqa: E402
from compliance_rules import (  # noqa: E402
    detect_author_desc_in_thoughts,
    load_compliance_map,
    scan_minor_context_redlines,
    scan_text_compliance,
    verify_quotes_preserved,
)
from scene_volume import BRIEF_BODY, BRIEF_MIN, REGULAR, TARGET, measure_scene, scene_timing  # noqa: E402
from screenplay_headers import HEADERS_2, HEADERS_5, detect_headers  # noqa: E402

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
ALL_HEADERS = HEADERS_2 + HEADERS_5[1:]
VALID_SEASONS = {'春', '夏', '秋', '冬', '春季', '夏季', '秋季', '冬季', '季节未知'}

DIALOGUE = re.compile(r'^([^▲\s（）：:]+)（([^（）\n]+)）：([“"])(.+)([”"])$')
SECOND_SPEAKER = re.compile(r'[”"]\s*[，,；;。！？!?]?\s*([^▲\s（）：:“”"]+)（[^（）\n]+）\s*[：:]\s*[“"]')
# 一个 ▲ 可以有多句话。不能只检查第一句，否则第二句起的发声会被当作画面吞掉。
INLINE_VOICE = re.compile(
    r'[^\s（）“”"：:，,。！？!?；;▲]（[^（）\n]+）\s*[：:]\s*[“"]'
    r'|(?:说|问|答|喊|叫|吼|开口|低语|嘀咕|自言自语'
    r'|(?:说|问|答|喊|叫|吼|回|应|低声|厉声|轻声|沉声|冷声|笑|怒|喝|回身|转身|回头|转头|开口)道)\s*[：:]\s*[“"]'
)
THOUGHT_CHANNELS = {'心声', '内心独白', 'os'}
VIDEO_CHANNELS = {'视频画面', '视频通话'}
SPECIAL_CHANNELS = THOUGHT_CHANNELS | VIDEO_CHANNELS | {'电话', '画外音', '群消息配音'}
REMOTE_MARKERS = VIDEO_CHANNELS | {'电话', '画外音', '群消息配音', '仅声音'}
ACTION_CROWD_WORD_RE = re.compile(r'[\u4e00-\u9fff]{2,8}群像')
STANDALONE = re.compile(r'^画面文字【([^【】\n]*)】。$')
STUB = re.compile(r'^(同上|同前|延续|不变|略|见上一条)[。！!]?\s*$')
LAZY_CONTINUATION_RE = re.compile(r'(承接上一(?:分镜|条|场)|原场相关物品|不重置人物进场)')
FUTURE_MOVE_IN_HEADER_RE = re.compile(r'(随后走向|随后走到|随后进入|随后下车|随后离开|稍后走到)')
REVERSE_STATE_POLLUTION_RE = re.compile(r'(泥已洗掉|血已擦净|伤已好|无伤|未受伤|急性不适缓解|双手空着)')
NON_POSITION_RE = re.compile(r'^(?:[零一二三四五六七八九十百千万两数若干多\d]+[名人位个]|仅背景无对白|仅背景|无对白|仅宿主可见|无)$')
MICRO_ZONE_SUFFIX_RE = re.compile(r'(高台侧边|高台|长椅旁|小桌旁|餐桌旁|沙发前|沙发旁|门口内侧|门边|角落|一侧|侧边|桌边|床边)$')
SNOW_STATE_RE = re.compile(r'(雪|冰封|霜雪)')
# 季节要构成时间短语。地名“春风茶楼”“暮春客栈”不代表时间跳跃。
CROSS_SEASON_CARD_RE = re.compile(
    r'月后|年后|次年|积雪消融'
    r'|(?:^|[·，,、｜|\s])(?:(?:[零〇一二三四五六七八九十\d]+|当|今|明|来|同|翌)年)?'
    r'(?:[初早仲盛暮晚深寒隆开入立]?[春夏秋冬](?:季|天|初|末|日|分|至)?){1,2}'
    r'(?=$|[·，,、｜|\s]|的?(?:清晨|凌晨|早晨|上午|中午|正午|午后|下午|傍晚|黄昏|夜里|深夜|某日|某天))'
)



BARE_GENERIC_SPEAKERS = {
    '路人', '行人', '男人', '女人', '男子', '女子', '众人', '大家', '全员', '群演', '群众',
    '网友', '水友', '粉丝', '观众', '村民', '弟子', '学生', '同学', '店员', '食客', '室友', '同事',
    '路人甲', '路人乙', '路人丙', '网友甲', '网友乙', '网友丙', '观众甲', '观众乙',
}
GROUP_SPEAKER_RE = re.compile(r'(群像|群体|·成员|成员[0-9一二三四五六七八九十]+$)')
CARD_SUMMARY_RE = re.compile(
    r'(商议过?后|商量过?后|解释后|交流后|激战后|战斗结束|合作(?:顺利)?达成|签完了?(?:协议|合同)'
    r'|成功拿下|问题解决|一番.+后'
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
    r'(笑容像[^。！？!?；;]+春风|仿佛时间凝固|时间仿佛静止|如同被收割|久久没有落下|久久未落|在空中缓慢旋转|气氛变得微妙起来|整间[^。！？!?；;]+的气氛都变了)'
)
HIDDEN_DASH_THOUGHT_RE = re.compile(
    r'——[^。！？!?；;]*(从来没见过|以前[^。！？!?；;]*从没|原本计划|这意味着|不是[^。！？!?；;]*而是|他知道[^。！？!?；;]+需要|心里清楚|从未正眼)'
)
OUTFIT_FABRICATION_RE = re.compile(
    r'(身穿一袭|穿着一(?:件|身)(?:黑色|白色|红色|蓝色|灰色|碎花|真丝|定制)|一袭(?:白衣|黑衣|红裙|长衫|青衫)|西装革履)'
)
SYS_CLOTHING_RE = re.compile(r'(衣袖|衣角|衣摆|衣领|长袍|衣衫|裙摆|外套|西装)')
COLD_START_VAGUE_RE = re.compile(r'(那件事|那个东西|按刚才说的|之前说的那个|他交代的事)')
SUBJECTLESS_ACTION_RE = re.compile(r'^(继续|接着|依然|还是|随后|然后)(看着|听着|站在|坐着|走着|等着|沉默|不动)[。！!]?$')

# 仅用于审读提示。长短结合句间切换信号判断，不设每场对白下限或单句字数上限。
CONTENT_CHAR = re.compile(r'[\u4e00-\u9fff0-9A-Za-z]')
INTENSIFIER = re.compile(r'剧烈|猛烈|疯狂|拼命|死死|狠狠|重重|猛地|猛然|陡然|骤然|轰然|迅速|飞快|急速')


def outside_quotes(line: str) -> str:
    """只保留外层引号和引号外的文字，避免把屏幕原文或转述中的署名当成发声。"""
    pairs = {'“': '”', '"': '"', '‘': '’', '「': '」', '『': '』'}
    ends: list[str] = []
    result: list[str] = []
    for char in line:
        if ends and char == ends[-1]:
            ends.pop()
            if not ends:
                result.append(char)
        else:
            if not ends:
                result.append(char)
            if char in pairs:
                ends.append(pairs[char])
    return ''.join(result) if not ends else line


def action_review(body: str) -> str | None:
    """同一个短语重复修饰，或一小段内连续堆叠多个强调词。"""
    matches = list(INTENSIFIER.finditer(body))
    for i, m in enumerate(matches):
        if i and m.group() == matches[i - 1].group():
            gap = body[matches[i - 1].end():m.start()]
            if len(gap) <= 10 and not re.search(r'[，,。！？!?；;]', gap):
                return f'近处重复“{m.group()}”，请检查能否只留一次，用动作结果表现力度。'
        if i >= 3 and m.end() - matches[i - 3].start() <= 45:
            terms = '、'.join(x.group() for x in matches[i - 3:i + 1])
            return f'相邻动作连续使用“{terms}”，可删去重复强调，保留关键动作、特效和结果。'
    return None


def multiple_speech_beats(words: str, length: int) -> bool:
    """避免把短促呼唤、口吃、同一气口的并列清单误作多层台词。"""
    if length >= 55:
        return True  # 仅提示试读，覆盖缺少句末标点的长段。
    if length < 35:
        return False
    parts = re.split(r'[。！？!?；;]+|…{2,}', words)
    return sum(len(CONTENT_CHAR.findall(p)) >= 5 for p in parts) >= 3


def speech_only(text: str) -> str:
    """过滤剧本非发声行，保留小说叙述中的引号及原始行号。"""
    return '\n'.join(
        '' if line.lstrip().startswith(('▲', '画面文字【', *ALL_HEADERS)) else line
        for line in text.removeprefix('\ufeff').splitlines()
    )


def validate(
    text: str,
    source_text: str | None = None,
    compliance_data: dict[str, Any] | None = None,
    *,
    require_five: bool = False,
    require_two: bool = False,
    scene_seconds: list[float] | None = None,
    scene_catalog: list | dict | None = None,
    no_sun_moon: tuple[str, ...] = (),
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
        partial = scan_text_compliance(text, compliance_data)
        return {'ok': False, 'story_review': review_scenes(text), 'wording_review': partial['wording_review'], 'records': 0, 'cards': 0, 'header_lines': None, 'errors': errors, 'warnings': warnings}

    groups: list[list[tuple[int, str]]] = []
    group_starts = [2]
    current: list[tuple[int, str]] = []
    for number, line in enumerate(lines[1:-1], 2):
        if line == SEP:
            groups.append(current)
            group_starts.append(number + 1)
            current = []
        else:
            current.append((number, line))
    groups.append(current)

    def headers_for(rows: list[tuple[int, str]]) -> tuple[str, ...]:
        return detect_headers([line for _, line in rows[:5]])

    def is_scene(rows: list[tuple[int, str]]) -> bool:
        prefixes = headers_for(rows)
        return len(rows) > len(prefixes) and all(
            rows[i][1].startswith(prefix) for i, prefix in enumerate(prefixes)
        )

    continuity = Continuity(scene_catalog, no_sun_moon)
    first_headers: tuple[str, ...] | None = None
    mixed_headers = False
    cards = 0
    scene_index = 0
    scene_dialogue_counts: list[int] = []
    volumes: list[dict[str, Any]] = []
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
            continuity.transition(card_content)
            if not card_content.strip():
                fail(card_line_no, 'empty_card', '转场字卡不能为空。请写明时间、地点或闪回标识。')
            previous = groups[group_index - 1] if group_index > 0 else []
            following = groups[group_index + 1] if group_index < len(groups) - 1 else []
            if not is_scene(previous) or not is_scene(following):
                fail(card_line_no, 'standalone_neighbors', '独立画面文字必须位于两个完整剧情 RECORD 之间，不能在首尾或连续出现')
            if CARD_SUMMARY_RE.search(card_content):
                fail(card_line_no, 'card_plot_summary', f'转场抬头只准写时间和空间（及闪回标识），严禁写具体事件、活动名或剧情结果，请将事件直接写成剧情：【{card_content}】')
            if '闪回' not in card_content and '回到现实' not in card_content and CROSS_SEASON_CARD_RE.search(card_content):
                saw_season_jump_card = True
                snow_active_scenes.clear()
            continue

        if standalone_rows:
            fail(standalone_rows[0][1], 'standalone_position', '画面文字必须独占前后各一个 _::~RECORD::~_ 的单行区块，严禁放在场景正文中')
        if not group:
            fail(group_starts[group_index], 'empty_record', '分隔符两侧必须为完整 RECORD 或独立画面文字区块')
            continue

        scene_index += 1
        headers = headers_for(group)
        five = headers == HEADERS_5
        header_count = len(headers)
        label = '五项表头' if five else '两行表头'
        if first_headers is None:
            first_headers = headers
            if require_two and five:
                fail(group[0][0], 'two_headers_required', '本次正式稿要求融合两行表头（场景：【内/外 地点｜季节｜时段｜光线】＋人物：【……】），物品直接写进正文 ▲。')
            elif require_five and not five:
                fail(group[0][0], 'five_headers_required', '本次校验指定了旧版五项表头。请补齐场景、环境信息、人物/站位、人物状态和关键物品。')
        elif first_headers != headers:
            mixed_headers = True
            fail(group[0][0], 'mixed_headers', f'本场使用{label}，与首场不一致。全稿只能使用同一种表头。')
        for number, line in group:
            if not line.strip():
                fail(number, 'blank_line', '剧本全文行间严禁出现空行')
            elif line != line.strip():
                fail(number, 'whitespace', '行首尾不能有多余空白字符')

        # 始终保留原始行号。缺行时先报告第一个错位，避免把后面的画面误当表头继续报错。
        values: list[str] = []
        for i, prefix in enumerate(headers):
            if i >= len(group) or not group[i][1].startswith(prefix):
                fail(group[0][0] + i, 'header_order', f'{label}必须完整且严格按顺序，此处应为“{prefix}”。同地拆场后也要重写完整表头。')
                break
            number, row = group[i]
            raw = row[len(prefix):].strip()
            if (five and not (prefix == '人物状态：' and raw == '无')) or (require_two and not five):
                if not raw.startswith('【') or not raw.endswith('】') or raw.count('【') != raw.count('】'):
                    fail(number, 'header_brackets', f'{prefix}请用【】包住内容。')
            val = raw.removeprefix('【').removesuffix('】').strip()
            values.append(val)
            if not val or STUB.fullmatch(val):
                fail(number, 'header_value', f'{prefix} 必须完整填写本场第 0 秒最新内容，严禁留空或写“同上/略”')
            elif LAZY_CONTINUATION_RE.search(val):
                fail(number, 'lazy_continuation_header', f'{prefix} 严禁使用“承接上一分镜”等机器占位语，必须直接写出当前实态')
        if len(values) != header_count:
            continue

        # 两种表头共用场景连续性校验。仅显式季节触发跨季判断，不猜旧稿自由环境文本的季节。
        sc_no = group[0][0]
        env_no = group[1][0] if five else sc_no
        sc_raw = values[0]
        if five:
            loc_slot, environment = sc_raw, values[1]
            if re.search(r'[｜|]', loc_slot):
                fail(sc_no, 'scene_header_slots', '五项表头的场景栏只写地点，季节、时段和天气写入环境信息栏。')
            season_slot = ''
            if require_five or re.search(r'[｜|]', environment):
                env_slots = [s.strip() for s in re.split(r'[｜|]', environment)]
                if len(env_slots) != 3 or not all(env_slots):
                    fail(env_no, 'environment_slots', '分格环境信息请完整填写【季节｜时段｜天气或光线】。')
                else:
                    season_slot = env_slots[0]
            state_match = REVERSE_STATE_POLLUTION_RE.search(values[3])
            if state_match:
                fail(group[3][0], 'reverse_pollution_in_person_state', f'人物状态中“{state_match.group(1)}”是反向描述。只写可见差异，没有差异写“人物状态：无”。')
            # 情绪和动作可能与物理状态同现，交给作者复核，不按词语判定情节。
            if re.search(r'紧张|着急|兴奋|愤怒|懊悔|犹豫|害怕|震惊|决定要|打算去|站在|坐在|正走向|手持|手里拿', values[3]):
                warn(group[3][0], 'state_field_review',
                     '人物状态只留影响连续性的客观外观。请将情绪、站位或持物分别放入表演、人物/站位或关键物品。')
            if re.search(r'随后|稍后|即将|下一刻|中途才|之后才', values[4]):
                warn(group[4][0], 'item_timing_review',
                     '关键物品疑似提前写出后续变化。核对本条首拍的物品归属，把交接过程放进正文。')
        else:
            slots = [s.strip() for s in re.split(r'[｜|]', sc_raw)]
            if len(slots) != 4 or not all(slots):
                fail(sc_no, 'scene_header_slots', f'场景栏须按四格填写【内/外 标准场景名｜季节｜时段｜天气或室内光线】，当前为【{sc_raw}】。')
            loc_slot = slots[0]
            season_slot = slots[1] if len(slots) >= 2 else ''
            environment = slots[-1]

        if loc_slot.startswith('内外') or ((require_five or not five) and not loc_slot.startswith(('内 ', '外 '))):
            fail(sc_no, 'scene_int_ext_prefix', f'场景第1格须以“内 ”或“外 ”加空格开头（严禁写“内外”），当前为“{loc_slot}”。')
        clean_loc = re.sub(r'^(?:内外|内|外)\s+', '', FLASH.sub('', loc_slot)).strip()
        if clean_loc in ('内', '外', '无') or not clean_loc:
            fail(sc_no, 'scene_name_missing', '请在场景栏填写具体地点。')
        elif len(re.findall(r'[\u4e00-\u9fff]', clean_loc)) < 4:
            warn(sc_no, 'scene_name_too_short', f'标准场景名“{clean_loc}”不足四个汉字，建议写明具体建筑/空间名称')
        if season_slot and season_slot not in VALID_SEASONS:
            fail(env_no, 'invalid_season', f'季节只能填春、夏、秋、冬或季节未知，当前为“{season_slot}”。')
        seen_scene_bases.setdefault(split_location(clean_loc)[0], sc_no)
        continuity.scene(group_index + 1, scene_index, sc_no, env_no, loc_slot,
                         environment if five else '｜'.join(slots[1:]),
                         [row for _, row in group[header_count:]],
                         participants=values[2] if five else values[1])

        is_flashback = bool(FLASH.search(loc_slot))
        next_rows = groups[group_index + 1] if group_index + 1 < len(groups) else []
        leads_to_memory = bool(next_rows and FLASH.search(next_rows[0][1]) and
                               any(row.startswith('▲') for _, row in next_rows))
        season_norm = season_slot.replace('季', '')
        if not is_flashback and season_norm in {'春', '夏', '秋', '冬'}:
            if last_timeline_season and season_norm != last_timeline_season and not saw_season_jump_card:
                fail(
                    env_no,
                    'season_flip_flop',
                    f'连续时间线内季节从“{last_timeline_season}”突变为“{season_norm}”，未见跨季转场卡，请核对季节和转场。',
                )
            last_timeline_season = season_norm
            saw_season_jump_card = False
            if SNOW_STATE_RE.search(environment):
                snow_active_scenes.add(clean_loc)
            elif clean_loc in snow_active_scenes and season_norm == '冬':
                fail(
                    env_no,
                    'persistent_snow_dropped',
                    f'场景“{clean_loc}”前场已有下雪或积雪，本场雪停后仍处冬季。请保留地表或窗外覆雪状态。',
                )

        # 五项模式逐人检查首拍位置或参与通道，两行模式允许表头只列资产名。
        participants: dict[str, str] = {}
        crowd_assets: set[str] = set()
        part_index = 2 if five else 1
        part_no = group[part_index][0]
        part_text = values[part_index]
        if FUTURE_MOVE_IN_HEADER_RE.search(part_text):
            hint = '人物/站位只写首拍位置，后续移动写入正文 ▲ 行。' if five else '人物栏保留资产全称及必要标记，站位与移动过程写入正文 ▲ 行。'
            warn(part_no, 'future_move_in_header', hint)
        m_rev = REVERSE_STATE_POLLUTION_RE.search(part_text)
        if m_rev:
            fail(part_no, 'reverse_pollution_in_person_state', f'人物栏禁止写“{m_rev.group(1)}”等反向污染词或抽象医学词，常态不写，有差异只写正向可见外观')

        raw_tokens = re.split(r'[；;、](?![^（]*）)', part_text)
        for tok in raw_tokens:
            tok = tok.strip()
            m_tok = re.fullmatch(r'([^\s（）：:；;、，,]+)(?:（([^（）]+)）)?', tok)
            if not m_tok:
                if five:
                    fail(part_no, 'participants_format', f'无法识别“{tok}”。人物/站位须逐人写为“标准名（首拍位置或参与方式）”，以分号或顿号分隔。')
                elif require_two:
                    fail(part_no, 'participants_format', f'无法识别“{tok}”。人物栏须逐人写为“标准名”或“标准名（必要参照位置/可见状态/参与方式）”，以分号或顿号分隔。')
                continue
            p_name, p_desc = m_tok.group(1), (m_tok.group(2) or '').strip()
            if not five and p_name in participants:
                fail(part_no, 'participants_format', f'“{p_name}”在人物栏中重复登记，请合为一项。')
            if five:
                parts = [s.strip() for s in re.split(r'[，,；;、]', p_desc) if s.strip()]
                if not any(not (STUB.fullmatch(s) or NON_POSITION_RE.fullmatch(s)) for s in parts):
                    fail(part_no, 'participant_position', f'“{p_name}”缺少首拍位置或远程参与方式。请逐人补写，空镜写“无（无人）”。')
                if p_name == '无' and (p_desc != '无人' or len(raw_tokens) != 1):
                    fail(part_no, 'participants_format', '空镜写“无（无人）”，不能再列其他人物。')
                if p_name in participants:
                    fail(part_no, 'participants_format', f'“{p_name}”在人物/站位中重复登记，请合为一项。')
            participants[p_name] = p_desc
            if '群像' in p_name or '群体' in p_name or '仅背景' in p_desc or '无对白' in p_desc:
                crowd_assets.add(p_name)
            if re.search(r'成员[1-9]', p_desc):
                fail(
                    part_no,
                    'deprecated_group_member_speaker',
                    f'严禁在群体内编号“成员1/成员2”分配台词（{p_name}）：有对白角色必须拆出作为独立人物登记！',
                )
        if not participants and not five:
            fail(part_no, 'participants_format', '人物栏须填写本场出场标准名（顿号清爽罗列，群像或特殊形态可附简短括号），无人场写“无”。')

        if len(group) <= header_count:
            fail(group[-1][0], 'empty_body', '剧情 RECORD 缺少正文内容')
            continue

        # Body scan
        last_action_line: int | None = None
        scene_dialogues = 0
        first_body_line_no = group[header_count][0]
        has_live_bystanders = sum(
            p not in ('系统精灵', '系统', '无') and not any(marker in desc for marker in REMOTE_MARKERS)
            for p, desc in participants.items()
        ) >= 2

        for number, line in group:
            if '画面浮现转场文字' in line or (line.startswith('▲') and '画面文字【' in line):
                fail(number, 'inline_transition', '定位字幕必须改为双 RECORD 独立区块，不能并入 ▲ 动作行')
            m_outfit = OUTFIT_FABRICATION_RE.search(line)
            if m_outfit:
                warn(number, 'outfit_fabrication_check', f'检测到服装款式/颜色描写“{m_outfit.group(1)}”，请确认是否违反全角色服装外观禁写保护规则')

        for number, line in group[header_count:]:
            if not line.strip():
                continue
            if line.startswith(ALL_HEADERS):
                fail(number, 'header_in_body', '正文中出现额外表头，禁止一镜塞两地，请插入 _::~RECORD::~_ 分隔符')
                continue

            if line.startswith('▲'):
                body = line[1:].strip().removeprefix('【画面动作】').strip()
                if not body:
                    fail(number, 'empty_action', '▲ 后缺少具体画面动作内容')
                    continue
                if SUBJECTLESS_ACTION_RE.fullmatch(body):
                    fail(number, 'subjectless_vague_action', f'▲ 动作行缺少明确主语与动作对象：“{body}”，须写清具体人物标准名与动作落点')
                visible = outside_quotes(body)
                speaker_label = any(
                    re.search(r'(?:^|[。！？!?；;])\s*' + re.escape(name) + r'道?\s*[：:]\s*[“"]', visible)
                    for name in participants
                )
                if INLINE_VOICE.search(visible) or speaker_label:
                    fail(number, 'dialogue_in_triangle', '画面段内含发声。请将对白或心声按原顺序独立成行，保留发声前后的画面细节。')
                    continue
                modifier_issue = action_review(body)
                if modifier_issue:
                    warn(number, 'action_modifier_stacking', modifier_issue)
                # 只提示明显断在半句的相邻段落。不按句数、主体、转折词或 ▲ 数量拆分。
                if last_action_line == number - 1 and lines[number - 2].rstrip().endswith(('，', ',', '、')):
                    warn(number, 'action_continuation_review', f'第 {number - 1} 行停在半句。若两行描述同一连续事件，可合写为一个 ▲，保留全部动作、反应、结果及心声触发。')
                m_sum = ACTION_SUMMARY_RE.search(body)
                if m_sum:
                    fail(number, 'author_summary_in_action', f'▲ 动作行严禁出现作者概括或无形心理总结：“{m_sum.group(1)}”')
                m_lit = LITERARY_OR_SLOWMO_RE.search(body)
                if m_lit:
                    fail(number, 'literary_or_slowmo_in_action', f'▲ 动作行严禁文学比喻、抽象气氛或慢镜头废话：“{m_lit.group(1)}”')
                m_dash = HIDDEN_DASH_THOUGHT_RE.search(body)
                if m_dash:
                    fail(number, 'hidden_nonvisual_after_dash', '▲ 动作行破折号后严禁夹带心理判断、过往历史对比或动机解释，请改为台词或心声')
                if any('系统' in sentence and SYS_CLOTHING_RE.search(sentence)
                       for sentence in re.split(r'[。！？!?；;]', body)):
                    fail(number, 'system_clothing_forbidden', '系统精灵严禁出现任何衣服/袍袖相关描写')
                m_acrowd = ACTION_CROWD_WORD_RE.search(body)
                if m_acrowd:
                    warn(number, 'crowd_word_in_action', f'▲ 正文画面中出现生硬资产后缀“{m_acrowd.group(0)}”，建议改为自然表述（如去掉“群像”二字），资产全名仅保留在人物表头')
                if not STUB.fullmatch(body):
                    last_action_line = number
                continue

            match = DIALOGUE.fullmatch(line)
            if not match:
                example = '全称（表情，语气）' if five else '人物名（语气）'
                fail(number, 'body_format', f'非对白正文必须加 ▲。普通对白格式为 {example}：“对白”，特殊通道写 人物名（通道，语气）：“对白”。')
                continue

            name, performance, opening, words, closing = match.groups()
            if (opening, closing) not in (('“', '”'), ('"', '"')):
                fail(number, 'dialogue_quote_pair', '对白外层引号须成对使用。请统一使用中文双引号或英文双引号。')
            second = SECOND_SPEAKER.search(outside_quotes(line))
            if second:
                fail(number, 'multiple_dialogues_on_line', f'请将“{second.group(1)}”的发声独立成行，并核对本场人物登记。')
                continue
            scene_dialogues += 1
            voiced_chars = len(CONTENT_CHAR.findall(words))

            # 五项模式仅接受表头全称。两行模式的简称必须能唯一归并，归并后再核对禁声标记。
            candidates = [name] if name in participants else [
                p for p in participants if not five and len(name) >= 2 and p.endswith(name)
            ]
            if (name in BARE_GENERIC_SPEAKERS or GROUP_SPEAKER_RE.search(name)
                    or (len(candidates) == 1 and candidates[0] in crowd_assets)):
                fail(
                    number,
                    'speaking_character_must_be_individual',
                    f'“{name}”须用独立人物名发声。背景群像、标注无对白的资产及裸泛称不能发声。',
                )
            elif len(candidates) > 1:
                fail(number, 'ambiguous_speaker', f'“{name}”可对应本场多个人物（{"、".join(candidates)}），请使用表头全称。')
            elif not candidates or name == '无':
                hint = '请使用人物/站位中的完整标准名。' if five else '请用表头全称或至少两字的唯一后缀。'
                fail(number, 'unlisted_speaker', f'说话者“{name}”未在本场人物栏中唯一匹配。{hint}')

            normalized_perf = re.sub(r'\s+', '', performance).replace(',', '，')
            if normalized_perf in ('神情自然，平稳地说', '神情平静，平稳地说'):
                neutral_performances.setdefault(normalized_perf, []).append(number)

            fields = [p.strip() for p in re.split(r'[，,；;＋+]', performance) if p.strip()]
            channel = fields[0].casefold() if fields else ''

            if not leads_to_memory and not (is_flashback and channel in THOUGHT_CHANNELS and any(row.startswith('▲') for _, row in group)) and channel in {'画外音', '旁白', '心声', '内心', '内心独白', 'os', 'vo', 'v.o.'} and (
                re.search(r'回忆|想起|记得那|上回|上个月|那时候|那一年|当年|小时候|那天|那晚|那一夜|那一回|最后一次见|曾经|[一二三四五六七八九十几多百千零两0-9]+年前', words)
                or '回忆' in performance
            ) and not re.search(r'电话|录音|隔门|门外|广播|视频通话', performance):
                warn(number, 'memory_voice_review', '核实是否由声音代讲具体往事。按原文演出过去人物的动作、原话或同步声并接回当下。已演出的闪回、真实远端声源及无事实依据的主观判断请按语境复核。')
            if five and len(fields) < 2:
                fail(number, 'performance_fields', '五项表头稿的发声括号须写两项，普通对白写“（状态或表情，语气）”，特殊发声写“（通道，语气）”。')
            elif not fields:
                fail(number, 'performance_fields', '对白括号不能为空，须写出精炼可表演的神态或语气（如“怒声呵斥”“脸色骤变”“手臂发颤，惊怒”）')
            elif channel in SPECIAL_CHANNELS and len(fields) < 2:
                fail(number, 'performance_fields', f'特殊发声通道括号须包含【通道，语气】两项（以逗号分隔）：当前为“（{performance}）”')
            elif any(f.casefold() in SPECIAL_CHANNELS for f in fields[1:]):
                fail(number, 'performance_fields', f'发声通道须置于语气前，例如“（心声，迟疑）”或“（视频画面，急切）”。当前为“（{performance}）”')

            m_pact = PAREN_ACTION_RE.search(performance)
            if m_pact:
                warn(number, 'action_in_parentheses', f'对白括号内含跨空间过程动作“{m_pact.group(1)}”，建议将独立走位/交接动作拆为 ▲ 画面行')

            if len(fields) >= 2 and len(fields[0]) >= 2 and fields[0][:2] == fields[1][:2]:
                warn(number, 'synonym_stacking', f'对白括号疑似同义叠加：“（{performance}）”，建议让表情状态与说话语气承担不同信息')

            if name in ('系统精灵', '系统'):
                if '机械' in performance or '电子' in performance or '仅宿主可见' in performance:
                    fail(number, 'system_sprite_tag_error', f'系统精灵须按灵动角色表演，括号内禁止写机械/电子音或仅宿主可见：“（{performance}）”')

            is_thought = channel in THOUGHT_CHANNELS
            needs_speech_review = multiple_speech_beats(words, voiced_chars)
            if needs_speech_review:
                suggestion = ('请检查能否按判断变化拆开，每条心声前保留对应的 ▲ 触发画面。' if is_thought
                              else '请检查是否要在说话目的变化处停顿，将已有反应或答话放回对应位置。')
                warn(number, 'dialogue_beat_overload', f'“{name}”这段发声较长或包含多层意思。{suggestion}连读相邻台词，避免一口气说一大段。保留锁定原话，不按字数硬切。')
            if is_thought:
                all_thought_entries.append((number, name, words))
                if last_action_line != number - 1:
                    fail(number, 'thought_action', '每条心声的正上一行必须有具体的 ▲ 触发动作或现场变化画面')
                if source_text is None and voiced_chars > 65 and not needs_speech_review:
                    warn(
                        number,
                        'check_author_desc_in_thought',
                        f'单条心声达 {voiced_chars} 字，请核查是否夹入作者说明。传入 --source 可辅助检查文字重合。',
                    )

            if not is_thought and name not in ('系统精灵', '系统') and has_live_bystanders and ('系统' in participants or '系统精灵' in participants):
                if re.search(r'(系统|统子)', words):
                    warn(number, 'bystander_system_leak', f'本场有其他现场人物在场，“{name}”直接开口提及“系统/统子”有穿帮风险，请确认是否应改为（心声，…）')

            if scene_dialogues == 1 and len(words) <= 20 and COLD_START_VAGUE_RE.search(words):
                warn(number, 'cold_start_vague_pronoun', f'场首第一句台词出现指代不明词“{words}”，单看切片的观众易懵圈，建议点明具体争端标的')

            if not words.strip():
                fail(number, 'empty_dialogue', '对白内容不能为空')
        if is_flashback and not any(
            row.startswith('▲') and row[1:].strip(' 。…') not in ('', '闪回', '往事闪过', '回忆闪过')
            for _, row in group[header_count:]
        ):
            warn(first_body_line_no, 'flashback_action_review', '闪回缺少具体画面。核对当时人物的可见行为与声音来源。')

        volume = measure_scene([row for _, row in group[header_count:]])
        if scene_seconds is not None and scene_index <= len(scene_seconds):
            try:
                timing = scene_timing(scene_seconds[scene_index - 1])
            except ValueError as exc:
                fail(first_body_line_no, 'scene_seconds_invalid', f'第 {scene_index} 场。{exc}。')
            else:
                volume['timing'] = timing
                if timing['category'] == '超时':
                    fail(first_body_line_no, 'scene_over_30',
                         f"第 {scene_index} 场提供的时长为 {timing['seconds']} 秒，超过 30 秒。请在前一个完整结果处切开。")
                elif timing['category'] == '较短完整场':
                    volume['typical_range'] = list(BRIEF_BODY)
                    if volume['body_chars'] > BRIEF_BODY[1] and volume['review'] == 'normal':
                        volume['review'] = 'review'
                elif timing['category'] == '短场':
                    volume['typical_range'] = None
        volumes.append(dict(record=scene_index, line=first_body_line_no, **volume))
        if volume['review'] != 'normal':
            warn(first_body_line_no, 'record_split_suggestion',
                 f"第 {scene_index} 场正文 {volume['body_chars']} 字，画面 {volume['visual_chars']} 字，"
                 f"发声 {volume['voiced_chars']} 字。请试读并按先后检查动作、读屏、停顿、特效和反应。"
                 "若第二件事已开始或一场演不完，回到前一个完整结果处切开。勿删细节、加速或只合并 ▲。")

        scene_dialogue_counts.append(scene_dialogues)

    warnings.extend(continuity.issues)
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
                        f'全局场景一致性预警：“{base_b}”疑似在标准场景“{base_a}”后添加了局部微区域后缀“{tail}”。同一连续空间请统一为“{base_a}”，局部位置写入'
                        + ('人物/站位栏。' if first_headers == HEADERS_5 else '正文 ▲ 行。'),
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
        missing_quotes = verify_quotes_preserved(speech_only(source_text), speech_only(text), compliance_data)
        for mq in missing_quotes[:15]:
            warn(
                mq['source_line'],
                'source_quote_rephrased_check',
                f'源文第 {mq["source_line"]} 行原句未完整匹配：“{mq["expected_quote"][:45]}”。允许拆句和改写，请核对说话人、关键事实、数值及语气是否保留。',
            )
        for v in detect_author_desc_in_thoughts(source_text, all_thought_entries, compliance_data)[:20]:
            warn(
                v['line'],
                'thought_vs_narration_check',
                f'检测到“{v["speaker"]}”心声与源文叙述相似（“{v["matched_author_desc"]}”）：若属必要推理/判断/计划可保留，若属纯设定百科旁白建议外化为画面或对白',
            )

    if scene_seconds is not None and len(scene_seconds) != scene_index:
        fail(1, 'scene_seconds_count',
             f'共 {scene_index} 场剧情，收到 {len(scene_seconds)} 个时长。每场一个秒数，跳过独立字卡。')
    return {
        'ok': not errors,
        'story_review': review_scenes(text),
        'wording_review': scan_res['wording_review'],
        'records': scene_index,
        'scene_guidance': {
            'target_seconds': list(TARGET), 'regular_seconds': list(REGULAR),
            'brief_from_seconds': BRIEF_MIN, 'brief_body_chars': list(BRIEF_BODY),
            'seconds_supplied': scene_seconds is not None,
        },
        'cards': cards,
        'header_lines': len(first_headers) if first_headers and not mixed_headers else None,
        'continuity_review': continuity.report(),
        'unique_scenes': len(seen_scene_bases),
        'total_dialogues': sum(scene_dialogue_counts),
        'scene_volume': volumes,
        'errors': errors,
        'warnings': warnings,
        'scope': '按场分别统计画面正文与发声净字数，不能凭字数判断时长。五项或两行表头、场景一致性、独立发声、心声触发、系统精灵与合规检查，附动作和对白审读提示。原句比对可选，需人工核对语义。',
    }


def continuous_records(text: str) -> str:
    """从连续阅读稿生成校验用副本，不更改来稿或省略任何正文行。"""
    rows = text.removeprefix('\ufeff').splitlines()
    if not rows or not rows[0].startswith(HEADERS_5[0]) or any(row.strip() in (START, END, SEP) for row in rows):
        raise ValueError('连续稿须从场景表头开始，且不含 OUTPUT 或 RECORD 标记。工程稿请用原校验模式。')
    result = [START]
    for index, row in enumerate(rows):
        if index and (row.startswith(HEADERS_5[0]) or STANDALONE.fullmatch(row)):
            result.append(SEP)
        result.append(row)
    return '\n'.join([*result, END])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path, help='UTF-8 漫剧剧本正文 txt/md（仅包含一个 OUTPUT 块）')
    group_mode = parser.add_mutually_exclusive_group()
    group_mode.add_argument('--require-two', action='store_true', help='正式稿校验，要求融合两行表头【场景＋人物】。默认自动识别两行或旧版五项，同一稿件禁止混用')
    group_mode.add_argument('--require-five', action='store_true', help='兼容旧版五项表头校验。默认自动识别两行或五项，同一稿件禁止混用')
    parser.add_argument('--source', type=Path, default=None, help='可选，传入精修稿、小说或原剧本。原句匹配只作审读提示')
    parser.add_argument('--compliance', type=Path, default=None, help='可选：已确认的 01_合规与现实别名映射表.json')
    parser.add_argument('--no-sun-moon', action='append', default=[], metavar='地点词', help='仅按已确认设定检查无日月空间，可重复指定唯一地点词')
    parser.add_argument('--scenes', type=Path, help='可选，传入 scenes.json 或已有工程 locations.json 核对场景卡，不写入文件')
    parser.add_argument('--scene-seconds', nargs='+', type=float, metavar='SEC',
                        help='可选，逐场提供整体预演或生成设置秒数，跳过独立字卡。省略时只核对正文。')
    parser.add_argument('--continuous', action='store_true', help='校验无外框、无分隔符的纯阅读稿（自动兼容两行或五项表头），报告行号按内部工程稿计算')
    args = parser.parse_args()

    try:
        script_text = args.file.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        parser.exit(2, f'无法读取剧本稿件：{exc}\n')

    try:
        source_text = args.source.read_text(encoding='utf-8-sig') if args.source else None
    except (OSError, UnicodeError) as exc:
        parser.exit(2, f'无法读取 --source 指定的源稿：{exc}\n')
    if source_text is not None and not source_text.strip():
        parser.exit(2, '--source 指定的源稿为空，无法比对。\n')
    try:
        compliance_data = load_compliance_map(args.compliance)
    except (OSError, ValueError) as exc:
        parser.error(f'无法读取 --compliance 指定的映射表：{exc}')

    try:
        catalog = json.loads(args.scenes.read_text(encoding='utf-8-sig')) if args.scenes else None
        if args.scenes and catalog is None:
            raise ValueError('场景库不能为 null。')
        if args.continuous:
            script_text = continuous_records(script_text)
        result = validate(script_text, source_text=source_text, compliance_data=compliance_data,
                          require_five=args.require_five, require_two=args.require_two,
                          scene_seconds=args.scene_seconds,
                          scene_catalog=catalog, no_sun_moon=tuple(args.no_sun_moon))
    except (OSError, ValueError) as exc:
        parser.error(f'无法核验稿件或场景库。{exc}')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result['ok'] else 1)


if __name__ == '__main__':
    main()
