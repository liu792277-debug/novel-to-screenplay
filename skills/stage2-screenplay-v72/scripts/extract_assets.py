#!/usr/bin/env python3
"""从五项表头正式稿提取资产。可用 --voices 按角色标准名核对固定声线。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from continuity_review import FLASH, INTERIOR, split_location  # noqa: E402
from screenplay_headers import HEADERS_2, HEADERS_5, detect_headers  # noqa: E402
from extract_voice_map import voice_text, BARE, LINE as DIALOGUE, NON_SPEECH, ScriptReport, speech, split_tags  # noqa: E402

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
HEADERS = HEADERS_2  # 兼容旧调用方
SCENE_CARD_NOTE = '场景卡名按剧本原文登记，尚未与资产库核实。场号只计剧情，跳过转场字卡。'
PARTICIPANT = re.compile(r'([^\s（）：:；;、，,]+)(?:（([^（）]+)）)?')
STANDALONE = re.compile(r'^画面文字【[^【】\n]+】。$')
GROUP_SPEAKER = re.compile(r'群像|群体|·成员|成员[0-9一二三四五六七八九十]+$')
GROUP_SIZE = re.compile(r'(?:若干|数|多|几|[二三四五六七八九十百千两]|[2-9]|\d{2,})[余多来]?[名人位]')


def participation_mode(label: str) -> str | None:
    """以参与标记为准，避免从场景名称或手中道具推断远程身份。"""
    markers = [s.strip() for s in re.split(r'[，,；;、／/]', label)]
    if any(s.startswith(('视频画面', '视频通话', '视频端', '远程视频')) for s in markers):
        return '视频画面'
    if '群消息配音' in markers:
        return '群消息配音'
    if any(s in ('电话', '电话远程', '电话端', '电话另一端', '电话仅声音', '电话中') for s in markers):
        return '电话远程'
    if '画外音' in markers:
        return '画外音'
    if '仅声音' in markers:
        return '仅声音'
    return None


def item_entries(text: str):
    """保留每个条目的归属、位置等限定，括号内的顿号不拆。"""
    start = depth = 0
    for i, char in enumerate(text):
        if char in '（(【[':
            depth += 1
        elif char in '）)】]':
            depth = max(depth - 1, 0)
        elif not depth and char in '；;、':
            yield text[start:i].strip()
            start = i + 1
    yield text[start:].strip()


def infer_crowd_diversity_spec(crowd_name: str, scene_name: str) -> tuple[str, str, str]:
    # 明确的群体身份优先，不能因路过学校或出现在门口就推断年龄、职业和动作。
    faces = '国字方脸、圆脸、清瘦长脸、鹅蛋脸、菱形脸错落分布'
    features = '年龄随原文身份，在允许范围内拉开层次。眼型、鼻梁、眉形、身高与轮廓各异，避免复制同一张脸'
    hair = '发型轮廓和视线方向错开，反应依本场动作，禁止整齐划一'
    if any(k in crowd_name for k in ('市民', '居民', '街坊', '路人', '行人', '乘客')):
        features = '按人群构成安排青年、中年和年长者。眼型、鼻梁与下颌轮廓各异，高矮胖瘦自然错落'
        hair = '短寸、偏分、披发和低马尾等轮廓错开，视线落点各异'
    elif any(k in crowd_name for k in ('弟子', '修士', '门徒', '宗门')):
        features = '按门派与辈分区分年龄，眉形、眼型、鼻梁和体格各异'
        hair = '发式依时代与原文，束发高度和轮廓有变化，切勿统一表情和动作'
    elif any(k in crowd_name for k in ('同学', '学生', '校友', '考生')):
        features = '年龄符合原文教育阶段，脸型、眼型、鼻梁、身高和体态错开'
        hair = '发长、分缝与轮廓自然变化，依现场情境安排反应'
    elif any(k in crowd_name for k in ('观众', '来宾', '宾客')):
        features = '年龄依活动与原稿，眼型和下颌轮廓明确区分，前排后排体态错位'
        hair = '短发、长发和盘发轮廓有差异，反应服从剧情'
    if re.search(r'奔逃|逃离|逃难|逃生|逃散|逃命|疏散', crowd_name):
        hair = '发型轮廓各异。奔跑步幅、转头方向和避让时机错开，保持疏散方向与现场一致'
    return faces, features, hair


def parse_screenplay_assets(text: str, *, collect_speeches: bool = True) -> dict:
    """旧版逐句对照接口可保留行号和台词。正式稿搭配声音档案时只统计发声。"""
    lines = text.removeprefix('\ufeff').splitlines()
    s_idx = 0
    if START in lines and END in lines:
        s_idx = lines.index(START) + 1
        e_idx = lines.index(END)
        lines = lines[s_idx:e_idx]

    raw_groups: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    for number, ln in enumerate(lines, s_idx + 1):
        if ln.strip() == SEP:
            raw_groups.append(cur)
            cur = []
        elif ln.strip():
            cur.append((number, ln.strip()))
    raw_groups.append(cur)

    characters: dict[str, dict] = {}
    scenes_registry: dict[str, dict] = {}
    item_records: dict[str, dict] = {}
    conflicts: list[str] = []
    scene_no = 0
    record_headers: list[dict] = []

    speeches = []
    for rows in raw_groups:
        grp = [x for _, x in rows]
        if not grp or (len(grp) == 1 and STANDALONE.fullmatch(grp[0])):
            continue
        headers = detect_headers(grp)
        if not all(i < len(grp) and grp[i].startswith(prefix) for i, prefix in enumerate(headers)):
            conflicts.append(f'R{scene_no + 1} 表头不完整或顺序有误，无法提取。应依次为{"、".join(headers)}')
            continue

        scene_no += 1
        fields = [line[len(prefix):].strip().removeprefix('【').removesuffix('】').strip()
                  for prefix, line in zip(headers, grp)]
        if headers == HEADERS_5:
            sc_raw, env_info, part_text, state, items = fields
            loc_slot = sc_raw
            for item in dict.fromkeys(item_entries(items)):
                if not item or item == '无':
                    continue
                # “物名（位置、归属等）”按同一物名索引，原文逐条保留，供核实同名物件。
                name = re.sub(r'[（(].*[）)]$', '', item).strip() or item
                prop = item_records.setdefault(name, {'name': name, 'records': [], 'entries': []})
                if not prop['records'] or prop['records'][-1] != scene_no:
                    prop['records'].append(scene_no)
                prop['entries'].append({'record_index': scene_no, 'text': item})
        else:
            sc_raw, part_text = fields
            loc_slot, *environment = [s.strip() for s in re.split(r'[｜|]', sc_raw)]
            env_info = '｜'.join(environment)
            state = items = None  # 两行稿未单列状态与物品，不等于明确写了“无”。
        season = re.split(r'[｜|，,、\s]', env_info, maxsplit=1)[0].strip()
        season_slot = season if re.fullmatch(r'[春夏秋冬]季?|季节未知', season) else '未标'
        record_headers.append({
            'record_index': scene_no,
            'header_lines': grp[:len(headers)],
            'scene_header': sc_raw,
            'environment_header': env_info,
            'participants_header': part_text,
            'character_state_header': state,
            'key_items_header': items,
        })

        # 地点索引保留内外、战损等状态。引用名仅去掉表头标记，不按环境补造时段后缀。
        clean_scene_key, _ = split_location(loc_slot)
        card_name = INTERIOR.sub('', FLASH.sub('', loc_slot).strip()).strip()
        sc_entry = scenes_registry.setdefault(clean_scene_key, {
            'name': clean_scene_key,
            'season': season_slot,
            'environments': [],
            'records': [],
            'cards': {},
        })
        if sc_entry['season'] == '未标':
            sc_entry['season'] = season_slot
        if env_info and env_info not in sc_entry['environments']:
            sc_entry['environments'].append(env_info)
        sc_entry['records'].append(scene_no)
        uses = sc_entry['cards'].setdefault(card_name, {})
        uses.setdefault(env_info, []).append(scene_no)

        scene_participants: dict[str, str] = {}
        raw_tokens = re.split(r'[；;、](?![^（]*）)', part_text)
        for tok in raw_tokens:
            tok = tok.strip()
            if not tok:
                continue
            m = PARTICIPANT.fullmatch(tok)
            if not m:
                conflicts.append(f'R{scene_no} 人物条目“{tok}”无法识别，请检查括号和分隔符。')
                continue
            p_name, p_pos = m.group(1).strip(), (m.group(2) or '').strip()
            if p_name == '无':
                continue
            if p_name in scene_participants:
                conflicts.append(f'R{scene_no} 人物“{p_name}”重复登记，请核实标准名。')
                continue
            scene_participants[p_name] = p_pos
            entry = characters.setdefault(p_name, {
                'name': p_name,
                'first_record': scene_no,
                'records': [],
                'scenes': [],
                'positions': [],
                'dialogue_count': 0,
                'tones': [],
                'modes': set(),
                'marked_silent_crowd': False,
            })
            if scene_no not in entry['records']:
                entry['records'].append(scene_no)
            if clean_scene_key not in entry['scenes']:
                entry['scenes'].append(clean_scene_key)
            if p_pos:
                entry['positions'].append(f'R{scene_no}:{p_pos}')
            if ('群像' in p_name or '群体' in p_name or
                    (GROUP_SIZE.search(p_pos) and ('仅背景' in p_pos or '无对白' in p_pos))):
                entry['marked_silent_crowd'] = True
            if mode := participation_mode(p_pos):
                entry['modes'].add(mode)

        for number, body_line in rows[len(headers):]:
            if NON_SPEECH.match(body_line):
                continue
            dm = DIALOGUE.fullmatch(body_line) or BARE.fullmatch(body_line)
            if not dm:
                continue
            sp_name, perf = dm['name'].strip(), dm.groupdict().get('note', '')
            if collect_speeches:
                speeches.append(speech(number, sp_name, split_tags(perf), dm['words']))
            if GROUP_SPEAKER.search(sp_name):
                conflicts.append(f'R{scene_no} “{sp_name}”不得以群像或组内编号发声，请独立建档。')
                continue
            candidates = [sp_name] if sp_name in scene_participants else [
                p for p in scene_participants if len(sp_name) >= 2 and p.endswith(sp_name)]
            if len(candidates) != 1:
                reason = '简称不唯一' if candidates else '未登记'
                conflicts.append(f'R{scene_no} 发声人“{sp_name}”{reason}，请在人物栏和对白中使用独立标准名。')
                continue
            sp_name = candidates[0]
            entry = characters[sp_name]
            if '无对白' in scene_participants[sp_name] and not entry['marked_silent_crowd']:
                conflicts.append(f'R{scene_no} “{sp_name}”本场标注无对白却出现发声，请核对。')
            entry['dialogue_count'] += 1
            if perf and len(entry['tones']) < 4 and perf not in entry['tones']:
                entry['tones'].append(perf)
            if mode := participation_mode(perf):
                entry['modes'].add(mode)

    core_chars: list[dict] = []
    speaking_supporting: list[dict] = []
    silent_crowds: list[dict] = []

    for name, info in characters.items():
        info['modes'] = sorted(info['modes'])
        if info['marked_silent_crowd'] and info['dialogue_count'] > 0:
            conflicts.append(f'角色资产冲突：“{name}”被标记为背景群像，但实际说了 {info["dialogue_count"]} 句台词！必须拆分为独立人物！')

        if name in ('系统精灵', '系统') or (info['dialogue_count'] >= 3 or (info['dialogue_count'] >= 1 and len(info['records']) >= 2)):
            core_chars.append(info)
        elif info['dialogue_count'] >= 1 or not info['marked_silent_crowd']:
            speaking_supporting.append(info)
        else:
            silent_crowds.append(info)

    if not record_headers and not conflicts:
        conflicts.append('没有可提取的剧情 RECORD，请检查表头与分隔符。')
    for sc in scenes_registry.values():
        sc['cards'] = [{'name': name, 'environment_records': uses}
                       for name, uses in sc['cards'].items()]
    return ScriptReport(speeches, **{
        'ok': not conflicts,
        'total_records': scene_no,
        'core_characters': core_chars,
        'individual_supporting_characters': speaking_supporting,
        'silent_background_crowds': silent_crowds,
        'pure_scenes': list(scenes_registry.values()),
        'scene_card_note': SCENE_CARD_NOTE,
        'conflicts': conflicts,
        'record_headers': record_headers,
        'key_items': list(item_records.values()),
        'last_scene_snapshot': {**record_headers[-1], 'last_record_index': scene_no} if record_headers else {},
    })


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'声音档案中重复登记“{key}”。')
        result[key] = value
    return result


def read_voice_catalog(path: Path) -> dict[str, str]:
    """去掉旧声线中的具体岁数，兼容扁平表及带 voices 子表的档案。"""
    raw = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_unique_keys)
    if isinstance(raw, dict) and 'voices' in raw:
        if raw.get('ok') is False:
            raise ValueError('声音档案标有未通过的校验结果，请先处理档案冲突。')
        raw = raw['voices']
    if not isinstance(raw, dict):
        raise ValueError('声音档案须为按标准名索引的 JSON 对象，或包含此对象的 voices 子表。')
    for name, voice in raw.items():
        if not name or name != name.strip() or re.search(r'[,，\r\n]', name):
            raise ValueError(f'声音档案中的角色标准名“{name}”无效。')
        if (not isinstance(voice, str) or not voice.strip() or voice != voice.strip()
                or re.search(r'[。！？\r\n]|配音音色为', voice)):
            raise ValueError(f'“{name}”的固定声线须为非空单行短语，勿附加音色句前缀或句末标点。')
        raw[name] = voice_text(voice)
        if not raw[name]:
            raise ValueError(f'“{name}”缺少年龄以外的音色描述。')
    return raw


def attach_voice_catalog(data: dict, voices: dict[str, str]) -> None:
    """按正式稿已辨明的标准名核对，允许全剧档案含本批以外的角色。"""
    anchors = {}
    for category in ('core_characters', 'individual_supporting_characters'):
        for person in data[category]:
            if not person['dialogue_count']:
                continue
            name = person['name']
            if name not in voices:
                data['conflicts'].append(
                    f'正式稿中“{name}”发声 {person["dialogue_count"]} 句，声音档案缺少该标准名的固定声线。')
                continue
            clean = voice_text(voices[name])
            if not clean:
                data['conflicts'].append(f'“{name}”缺少年龄以外的音色描述。')
                continue
            anchors[name] = person['voice_anchor'] = clean
    data['voice_anchors'] = anchors
    data['ok'] = data['ok'] and not data['conflicts']


def _check_export_paths(args) -> None:
    paths = [p for p in (args.screenplay_file, args.voices, args.voice_script) if p is not None]
    for output in (args.output, args.json_export, args.voices_output):
        if output is None:
            continue
        if any(output.resolve() == p.resolve() or
               (output.exists() and p.exists() and output.samefile(p)) for p in paths):
            raise ValueError(f'导出路径“{output}”与输入或其他输出文件重复，请另选路径。')
        paths.append(output)


def render_markdown_table(data: dict, project_title: str = '当前项目') -> str:
    md: list[str] = [
        f'# 《{project_title}》角色、群像、场景与关键物品登记表',
        '',
        '## 一、 核心常驻角色与悬浮系统精灵（独立单人资产）',
        '| 标准名 | 固定基础音色锚点 | 角色属性定位 | 剧本实测表情与语气特征 | 首次登场 | 出场 RECORD | 累计发声句数 |',
        '| :--- | :--- | :--- | :--- | :--- | :--- | :--- |',
    ]
    if data['core_characters']:
        for c in data['core_characters']:
            is_sys = c['name'] in ('系统精灵', '系统')
            voice_anchor = '灵动鲜活精灵音（禁机械音）' if is_sys else '待锁定（音质+男/女声）'
            voice_anchor = c.get('voice_anchor', voice_anchor)
            role_note = '悬浮空中多动作多表情灵动精灵（默认仅宿主可见）' if is_sys else f"常驻核心角色（关联场景：{', '.join(c['scenes'][:2])}）"
            if c['modes']:
                role_note += '，参与方式含' + '、'.join(c['modes'])
            tones = '；'.join(c['tones'][:3]) or '待补充'
            recs = ', '.join(f'R{r}' for r in c['records'])
            md.append(f"| {c['name']} | {voice_anchor} | {role_note} | {tones} | R{c['first_record']} | {recs} | {c['dialogue_count']} |")
    else:
        md.append('| 暂无 | - | - | - | - | - | 0 |')

    md.extend([
        '',
        '## 二、 独立配角与无对白资产（含视频、电话与群消息人物）',
        '| 标准名 | 固定基础音色锚点 | 参与类型 | 首拍站位与状态摘要 | 表演语气特征 | 出场 RECORD | 发声句数 |',
        '| :--- | :--- | :--- | :--- | :--- | :--- | :--- |',
    ])
    if data['individual_supporting_characters']:
        for c in data['individual_supporting_characters']:
            mode_str = ' / '.join(c['modes']) if c['modes'] else ('现场无声独立资产' if c['dialogue_count'] == 0 else '现场互动独立人物')
            pos_str = c['positions'][0] if c['positions'] else c['scenes'][0]
            tones = '；'.join(c['tones'][:2]) or '无发声'
            recs = ', '.join(f'R{r}' for r in c['records'])
            voice = '待锁定' if c['dialogue_count'] else '本批无发声'
            voice = c.get('voice_anchor', voice)
            md.append(f"| {c['name']} | {voice} | {mode_str} | {pos_str} | {tones} | {recs} | {c['dialogue_count']} |")
    else:
        md.append('| 暂无 | - | - | - | - | - | 0 |')

    md.extend([
        '',
        '## 三、 无对白纯背景群像资产（零台词合并建档 · 强制千人千面反克隆规范）',
        '| 群像资产标准名 | 适用场景 | 脸型多样性组合（≥4种） | 五官骨相与年龄/体态跨度 | 发型轮廓与背景神态分工 | 出场 RECORD |',
        '| :--- | :--- | :--- | :--- | :--- | :--- |',
    ])
    if data['silent_background_crowds']:
        for g in data['silent_background_crowds']:
            sc_str = '、'.join(g['scenes'][:2])
            faces, features, hair = infer_crowd_diversity_spec(g['name'], sc_str)
            recs = ', '.join(f'R{r}' for r in g['records'])
            md.append(f"| {g['name']} | {sc_str} | {faces} | {features} | {hair} | {recs} |")
    else:
        md.append('| 本批暂无纯背景群像 | - | 方脸、圆脸、清瘦长脸、鹅蛋脸、菱形脸错落 | 青年至中老年混搭；高矮胖瘦错位，严禁同模克隆脸 | 发型轮廓各异；反应错落不齐步 | - |')

    scenes = data.get('pure_scenes', [])
    show_cards = any(c['name'] != INTERIOR.sub('', sc['name'])
                     for sc in scenes for c in sc.get('cards', []))
    md.extend([
        '',
        '## 四、 全局唯一标准场景名注册表',
        '',
        SCENE_CARD_NOTE,
        '',
        '| 标准场景名（含内/外） | ' + ('剧本引用卡名 | ' if show_cards else '') + '环境信息 | 关联 RECORD |',
        '| :--- ' * (4 if show_cards else 3) + '|',
    ])
    if scenes:
        by_record = {h['record_index']: h['environment_header'] for h in data.get('record_headers', [])}
        for sc in scenes:
            name = sc['name'].replace('|', r'\|')
            cards = sc.get('cards')
            if not cards:  # 兼容之前导出、没有分卡明细的登记表。
                fallback = '；'.join(sc['environments']) if not by_record else ''
                groups: dict[str, list[int]] = {}
                for r in sc['records']:
                    groups.setdefault(by_record.get(r, fallback), []).append(r)
                cards = [{'name': INTERIOR.sub('', sc['name']), 'environment_records': groups}]
            for card in cards:
                ref = card['name'].replace('|', r'\|') + ' | ' if show_cards else ''
                for env, records in card['environment_records'].items():
                    label = env.replace('|', r'\|')
                    recs = ', '.join(f'R{r}' for r in records)
                    md.append(f"| {name} | {ref}{label} | {recs} |")
    else:
        md.append('| 暂无 | - | - |')

    snap = data.get('last_scene_snapshot') or {}
    if snap:
        md.extend([
            '',
            f"## 五、 末条剧情 R{snap.get('last_record_index')} 的首拍快照",
            '表头记录本条开始时的情况。下一条承接前，须核对正文中发生的离场、伤势变化与物品交接。',
            '',
            '```text',
            *snap.get('header_lines', [f"场景：【{snap.get('scene_header')}】", f"人物：【{snap.get('participants_header')}】"]),
            '```',
        ])
    md.extend(['', '## 六、 关键物品汇总', '',
               '表头清单只作连续性追踪，不得逐条生成道具卡。场景图内已有物品不单独建卡。其余同一道具实际出镜满两个不同分镜必须建卡或复用。这里的 R 是场号，不能直接当镜号。',
               '按五项表头括号前的物名索引。归属、位置和状态保留原文，同名物件请按原文核对。'])
    if data.get('key_items'):
        for item in data['key_items']:
            md.append(f"- {item['name']}（{'、'.join('R' + str(r) for r in item['records'])}）")
            for entry in item['entries']:
                if entry['text'] != item['name']:
                    md.append(f"  - R{entry['record_index']} {entry['text']}")
    else:
        md.append('- 未提取到单列物品。')
    if any(h['key_items_header'] is None for h in data.get('record_headers', [])):
        md.append('- 两行旧稿未单列人物状态和关键物品，需结合正文核对。')
    md.extend(['', '## 七、 逐条剧情表头备忘'])
    for record in data.get('record_headers', []):
        md.extend(['', f"### R{record['record_index']}", '', '```text', *record['header_lines'], '```'])
    if data.get('conflicts'):
        md.extend(['', '## 提取冲突', *['- ' + c for c in data['conflicts']]])
    return '\n'.join(md) + '\n'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('screenplay_file', type=Path, help='五项表头剧本 txt/md 路径，兼容两行旧稿')
    parser.add_argument('--title', type=str, default='当前漫剧项目', help='项目名称')
    parser.add_argument('--output', type=Path, default=None, help='输出 Markdown 资产与场景注册表路径')
    parser.add_argument('--json-export', type=Path, default=None, help='可选：导出结构化 JSON 资产包路径')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--voices', type=Path, help='角色声音档案 JSON，按标准名核对每位实际发声者')
    source.add_argument('--voice-script', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--voices-output', type=Path, help='配合 --voices 导出本批发声者的标准名到固定声线映射，供角色卡校验')
    args = parser.parse_args()
    if args.voices_output and not args.voices:
        parser.error('--voices-output 须与 --voices 一起使用。')

    try:
        _check_export_paths(args)
        text = args.screenplay_file.read_text(encoding='utf-8-sig')
        data = parse_screenplay_assets(text, collect_speeches=bool(args.voice_script))
        if args.voices:
            attach_voice_catalog(data, read_voice_catalog(args.voices))
        elif args.voice_script:
            from extract_voice_map import extract_voice_map, attach_voices
            report = extract_voice_map(args.voice_script.read_text(encoding='utf-8-sig'))
            attach_voices(data, report)
    except (OSError, ValueError) as exc:
        data = {'ok': False, 'conflicts': [str(exc)]}
    if not data['ok']:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_markdown_table(data, args.title), encoding='utf-8')
    if args.json_export:
        args.json_export.parent.mkdir(parents=True, exist_ok=True)
        args.json_export.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.voices_output:
        args.voices_output.parent.mkdir(parents=True, exist_ok=True)
        args.voices_output.write_text(json.dumps(data['voice_anchors'], ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(data, ensure_ascii=False, indent=2))
    raise SystemExit(0 if data['ok'] else 1)


if __name__ == '__main__':
    main()
