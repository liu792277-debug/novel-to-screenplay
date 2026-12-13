#!/usr/bin/env python3
"""Extract & audit individual speaking characters, system sprite, high-diversity silent crowd assets, and global standard scene registry from V72 2-line header screenplays."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

START = '_::~OUTPUT_START::~_'
END = '_::~OUTPUT_END::~_'
SEP = '_::~RECORD::~_'
HEADERS = ('场景：', '人物：')
DIALOGUE = re.compile(r'^([^▲\s（）：:]+)（([^（）\n]+)）：[“"](.+)[”"]$')
PARTICIPANT = re.compile(r'(?:^|[；;、，,])\s*([^\s（）：:；;、，,]+)（([^（）]+)）')
STANDALONE = re.compile(r'^画面文字【[^【】\n]+】。$')


def infer_crowd_diversity_spec(crowd_name: str, scene_name: str) -> tuple[str, str, str]:
    combined = crowd_name + ' ' + scene_name
    if any(k in combined for k in ('宗', '门', '修', '仙', '殿', '武', '阁')):
        faces = '国字方脸、清癯长脸、圆润娃娃脸、棱角菱形脸、宽颌敦实脸、鹅蛋脸至少5种错落分布'
        features = '16—55岁跨度；浓眉深目、细长凤眼、圆眼塌鼻、鹰钩高鼻、络腮胡茬与清秀无须混搭；魁梧、颀长、精悍、微胖体态交错，严禁同模克隆脸'
        hair = '高束发冠、木簪半挽、利落短束、双髻、披肩碎发轮廓各异；有人抱剑侧目、有人探身低语、有人抚须凝望，严禁木偶式同步动作'
    elif any(k in combined for k in ('校', '班', '宿舍', '操场', '考场')):
        faces = '圆脸、瓜子脸、清瘦长脸、方圆脸、鹅蛋脸错落混搭'
        features = '18—23岁青春跨度；单眼皮、内双、大双、戴黑框/金属细框眼镜、小雀斑等骨相特征各异；高矮胖瘦自然参差，拒绝网红锥子脸'
        hair = '寸头、微分碎盖、齐肩短发、高马尾、丸子头、麻花辫轮廓鲜明；有人转笔抬头、有人扶眼镜张望、有人捂嘴轻笑'
    elif any(k in combined for k in ('演播', '舞台', '观众', '发布', '宴')):
        faces = '方脸、圆脸、长脸、心形脸、菱形高颧骨脸、鹅蛋脸多维分布'
        features = '20—50岁跨度；眉眼间距、鼻梁高低、下颌角宽窄明显区分；前排后排身形高低胖瘦错位，严禁复制粘贴同一张脸'
        hair = '背头、偏分短发、大波浪卷、利落盘发、空气刘海长直发各不相同；有人举手机拍摄、有人前倾瞪眼、有人侧头交谈'
    else:
        faces = '国字方脸、饱满圆脸、清瘦长脸、鹅蛋脸、宽下颌脸、菱形脸至少5种混搭'
        features = '青年、中年、中老年三代混搭；单双睑、高低鼻、法令纹、胡茬、眼镜等面部记忆点各不相同；高壮、匀称、精瘦、微胖体态拉开差距'
        hair = '短寸、三七分、盘发、低马尾、微卷短发轮廓各异；视线落点与肢体微动作自然错开，严禁千人一面与整齐划一动作'
    return faces, features, hair


def parse_screenplay_assets(text: str) -> dict:
    lines = text.removeprefix('\ufeff').splitlines()
    if START in lines and END in lines:
        s_idx = lines.index(START) + 1
        e_idx = lines.index(END)
        lines = lines[s_idx:e_idx]

    raw_groups: list[list[str]] = []
    cur: list[str] = []
    for ln in lines:
        if ln.strip() == SEP:
            raw_groups.append(cur)
            cur = []
        else:
            cur.append(ln.strip())
    raw_groups.append(cur)

    characters: dict[str, dict] = {}
    scenes_registry: dict[str, dict] = {}
    conflicts: list[str] = []
    scene_no = 0
    last_snapshot: dict = {}

    for grp in raw_groups:
        grp = [x for x in grp if x]
        if not grp or (len(grp) == 1 and STANDALONE.fullmatch(grp[0])):
            continue
        if not all(i < len(grp) and grp[i].startswith(HEADERS[i]) for i in range(len(HEADERS))):
            continue

        scene_no += 1
        sc_raw = grp[0][len(HEADERS[0]):].strip().removeprefix('【').removesuffix('】').strip()
        part_text = grp[1][len(HEADERS[1]):].strip().removeprefix('【').removesuffix('】').strip()

        slots = [s.strip() for s in re.split(r'[｜|]', sc_raw) if s.strip()]
        loc_slot = slots[0] if slots else sc_raw
        season_slot = slots[1] if len(slots) > 1 else '未标'
        env_info = '｜'.join(slots[1:]) if len(slots) > 1 else ''

        clean_scene_key = loc_slot.replace('（闪回）', '').strip()
        sc_entry = scenes_registry.setdefault(clean_scene_key, {
            'name': clean_scene_key,
            'season': season_slot,
            'environments': [],
            'records': [],
        })
        if env_info and env_info not in sc_entry['environments']:
            sc_entry['environments'].append(env_info)
        sc_entry['records'].append(scene_no)

        scene_participants: list[str] = []
        raw_tokens = re.split(r'[；;、](?![^（]*）)', part_text)
        for tok in raw_tokens:
            tok = tok.strip()
            if not tok:
                continue
            m = re.fullmatch(r'([^\s（）：:；;、，,]+)(?:（([^（）]+)）)?', tok)
            if not m:
                continue
            p_name, p_pos = m.group(1).strip(), (m.group(2) or '').strip()
            if p_name == '无':
                continue
            scene_participants.append(p_name)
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
            if '群像' in p_name or '群体' in p_name or '仅背景' in p_pos or '无对白' in p_pos:
                entry['marked_silent_crowd'] = True
            if '群消息配音' in p_pos:
                entry['modes'].add('群消息配音')
            elif '电话' in p_pos:
                entry['modes'].add('电话远程')

        for body_line in grp[len(HEADERS):]:
            dm = DIALOGUE.fullmatch(body_line)
            if not dm:
                continue
            sp_name, perf, _ = dm.groups()
            if sp_name not in scene_participants:
                matched_full = next((p for p in scene_participants if len(sp_name) >= 2 and p.endswith(sp_name)), None)
                if matched_full:
                    sp_name = matched_full
            entry = characters.setdefault(sp_name, {
                'name': sp_name,
                'first_record': scene_no,
                'records': [scene_no],
                'scenes': [clean_scene_key],
                'positions': [],
                'dialogue_count': 0,
                'tones': [],
                'modes': set(),
                'marked_silent_crowd': ('群像' in sp_name or '群体' in sp_name),
            })
            entry['dialogue_count'] += 1
            if len(entry['tones']) < 4 and perf not in entry['tones']:
                entry['tones'].append(perf)
            if '群消息配音' in perf:
                entry['modes'].add('群消息配音')
            elif any(k in clean_scene_key for k in ('宿舍', '客厅', '夜宵', '烧烤', '茶水间', '休息室')):
                entry['modes'].add('场外/切出互动')

        last_snapshot = {
            'last_record_index': scene_no,
            'scene_header': sc_raw,
            'participants_header': part_text,
        }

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

    return {
        'ok': not conflicts,
        'total_records': scene_no,
        'core_characters': core_chars,
        'individual_supporting_characters': speaking_supporting,
        'silent_background_crowds': silent_crowds,
        'pure_scenes': list(scenes_registry.values()),
        'conflicts': conflicts,
        'last_scene_snapshot': last_snapshot,
    }


def render_markdown_table(data: dict, project_title: str = '当前项目') -> str:
    md: list[str] = [
        f'# 《{project_title}》角色、千人千面群像与全局标准场景注册表（V72 两行表头版）',
        '',
        '## 一、 核心常驻角色与悬浮系统精灵（独立单人资产）',
        '| 标准名 | 固定基础音色锚点 | 角色属性定位 | 剧本实测表情与语气特征 | 首次登场 | 出场 RECORD | 累计发声句数 |',
        '| :--- | :--- | :--- | :--- | :--- | :--- | :--- |',
    ]
    if data['core_characters']:
        for c in data['core_characters']:
            is_sys = c['name'] in ('系统精灵', '系统')
            voice_anchor = '灵动鲜活精灵音（禁机械音）' if is_sys else '待锁定（年龄段+音质+男/女声）'
            role_note = '悬浮空中多动作多表情灵动精灵（默认仅宿主可见）' if is_sys else f"常驻核心角色（主要场景：{', '.join(c['scenes'][:2])}）"
            tones = '；'.join(c['tones'][:3]) or '待补充'
            recs = ', '.join(f'R{r}' for r in c['records'])
            md.append(f"| {c['name']} | {voice_anchor} | {role_note} | {tones} | R{c['first_record']} | {recs} | {c['dialogue_count']} |")
    else:
        md.append('| 暂无 | - | - | - | - | - | 0 |')

    md.extend([
        '',
        '## 二、 有对白独立配角、场外看屏网友与群消息人物（100%独立单人资产 · 一人一档）',
        '| 标准名 | 固定基础音色锚点 | 参与类型 | 首拍站位与状态摘要 | 表演语气特征 | 出场 RECORD | 发声句数 |',
        '| :--- | :--- | :--- | :--- | :--- | :--- | :--- |',
    ])
    if data['individual_supporting_characters']:
        for c in data['individual_supporting_characters']:
            mode_str = ' / '.join(c['modes']) if c['modes'] else ('现场无声独立人物' if c['dialogue_count'] == 0 else '现场互动独立人物')
            pos_str = c['positions'][0] if c['positions'] else c['scenes'][0]
            tones = '；'.join(c['tones'][:2]) or '纯动作戏独立角色'
            recs = ', '.join(f'R{r}' for r in c['records'])
            md.append(f"| {c['name']} | 待锁定 | {mode_str} | {pos_str} | {tones} | {recs} | {c['dialogue_count']} |")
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

    md.extend([
        '',
        '## 四、 全局唯一标准场景名注册表（跨章节原字复用 · 严禁加局部后缀拆碎）',
        '| 全局唯一标准场景名（含内/外） | 锁定季节 | 时段与光线记录 | 关联 RECORD |',
        '| :--- | :--- | :--- | :--- |',
    ])
    if data.get('pure_scenes'):
        for sc in data['pure_scenes']:
            envs = '；'.join(sc['environments'][:2])
            recs = ', '.join(f'R{r}' for r in sc['records'])
            md.append(f"| {sc['name']} | {sc['season']} | {envs} | {recs} |")
    else:
        md.append('| 暂无 | - | - | - |')

    snap = data.get('last_scene_snapshot') or {}
    if snap:
        md.extend([
            '',
            '## 五、 本批末尾现场硬快照（供下一批首条 RECORD 直接承接）',
            f"- **末场 RECORD {snap.get('last_record_index')} 场景栏**：`场景：【{snap.get('scene_header')}】`",
            f"- **末场人物栏**：`人物：【{snap.get('participants_header')}】`",
        ])
    return '\n'.join(md) + '\n'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('screenplay_file', type=Path, help='V72 两行表头剧本正式稿 txt/md 路径')
    parser.add_argument('--title', type=str, default='当前漫剧项目', help='项目名称')
    parser.add_argument('--output', type=Path, default=None, help='输出 Markdown 资产与场景注册表路径')
    parser.add_argument('--json-export', type=Path, default=None, help='可选：导出结构化 JSON 资产包路径')
    args = parser.parse_args()

    text = args.screenplay_file.read_text(encoding='utf-8-sig')
    data = parse_screenplay_assets(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_markdown_table(data, args.title), encoding='utf-8')
    if args.json_export:
        args.json_export.parent.mkdir(parents=True, exist_ok=True)
        args.json_export.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(data, ensure_ascii=False, indent=2))
    raise SystemExit(0 if data['ok'] else 1)


if __name__ == '__main__':
    main()
