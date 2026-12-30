#!/usr/bin/env python3
"""导入前只读检查场景卡的字段、名称长度和全表别名冲突。"""
import argparse
import json
from pathlib import Path
import re
import unicodedata


# 只核对视觉正文中的风格指令，保留物件上的引文、声线及具体形制。
STYLE_HINT = re.compile(
    r'画风|遵循前置提示词|风格待定|风格由用户|风格后期|超写实|电影级光影|渲染(?:风格|引擎)|(?:UE\s*5|虚幻引擎|PBR|Octane|Blender)(?![a-z])|'
    r'(?:2D|3D|三维|二维)\s*(?:动漫|动画|卡通|渲染|建模|CG|风格)|'
    r'写实(?:动物|人物|风|质感|主义)|真人质感|(?:国漫|日漫|韩漫|动漫|卡通|二次元|油画|水墨|水彩|素描|电影级|像素|插画|摄影|3D|2D|Q版|CG|手绘|漫画|古风插画)(?:风|效果|质感)|'
    r'(?:^|[，,。；、\s])(?:写实|二次元|国漫|动漫|卡通|3D|2D|CG|超写实|8K|4K)(?=[，,。；、\s]|$)', re.I)


def contains_style_hint(visual):
    return STYLE_HINT.search(re.sub(r'“[^”]*”|《[^》]*》|「[^」]*」', '', visual))


FIELDS = ('name', 'aliases', 'description')
HAN_NAMES = ('CJK UNIFIED IDEOGRAPH-', 'CJK COMPATIBILITY IDEOGRAPH-')


def _key(token):
    """仅比较时统一全半角、字母大小写和空白，保留卡片原文。"""
    return ''.join(unicodedata.normalize('NFKC', token).casefold().split())


def validate_scenes(cards, *, new_library=False):
    if not isinstance(cards, list):
        return {'ok': False, 'errors': [{'code': 'cards_format', 'message': '场景卡须为 JSON 数组。'}],
                'warnings': [], 'card_count': 0}
    errors = []
    seen = {}
    for index, card in enumerate(cards, 1):
        if (not isinstance(card, dict) or tuple(card) != FIELDS
                or not all(isinstance(value, str) for value in card.values())):
            errors.append({'index': index, 'code': 'fields',
                           'message': '须依次填写 name、aliases、description 三个字符串字段。'})
            continue

        name, aliases, description = (card[field] for field in FIELDS)

        def fail(code, message):
            errors.append({'index': index, 'name': name, 'code': code, 'message': message})

        if not name.strip() or name != name.strip() or re.search(r'[,，\r\n]', name):
            fail('invalid_name', '场景名不可为空、带首尾空格、含逗号或换行。')
        elif sum(unicodedata.name(ch, '').startswith(HAN_NAMES) for ch in name) < 4:
            fail('scene_name_short', '场景名至少含四个汉字，字母、数字和标点不计。')
        if contains_style_hint(description):
            fail('image_style', '请去掉生图风格或渲染指令，保留实际空间、材质和光线。')
        if not description.strip():
            fail('empty_description', '场景描述不可为空。')
        parts = [item.strip() for item in aliases.split(',')] if aliases else []
        if '' in parts or re.search(r'[，、；;\r\n]', aliases):
            fail('invalid_aliases', '多个别名用英文逗号分隔，不可夹空项。无别名时填空字符串。')
        for token in [name, *parts]:
            key = _key(token)
            if not key:
                continue
            if key in seen:
                first, previous = seen[key]
                fail('duplicate_token', f'“{token}”与第{first}张卡的“{previous}”重名或别名冲突。')
            else:
                seen[key] = (index, token)
    if new_library and not errors:
        # 仅适用于从零制作的完整库。增量包可能只带另一个版本，不能按单卡处理。
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'stage2-screenplay-v72/scripts'))
        try:
            from continuity_review import split_location
        finally:
            sys.path.pop(0)
        groups = {}
        for index, row in enumerate(cards, 1):
            base, suffix = split_location(row['name'])
            groups.setdefault(_key(base), []).append((index, row['name'], base, suffix))
        for group in groups.values():
            for index, name, base, suffix in group:
                if suffix and len(group) == 1:
                    errors.append(dict(index=index, name=name, code='single_time_suffix',
                                       message='新库只有一个版本，去掉时段后缀，具体光线写在描述中。'))
                elif not suffix and len(group) > 1:
                    errors.append(dict(index=index, name=name, code='unclear_time_variant',
                                       message='同地已有多个光照版本，逐张标明实际时段，或合并能共用的版本。'))
                if suffix and sum(unicodedata.name(ch, '').startswith(HAN_NAMES) for ch in base) < 4:
                    errors.append(dict(index=index, name=name, code='base_name_short',
                                       message='请用至少四个汉字标注具体地点，时段后缀不计入。'))
    return {'ok': not errors, 'errors': errors, 'warnings': [], 'card_count': len(cards)}


def _unique_fields(pairs):
    card = dict(pairs)
    if len(card) != len(pairs):
        raise ValueError('同一场景卡出现重复字段。')
    return card


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenes', type=Path, help='待导入的场景卡 JSON 数组')
    parser.add_argument('--new-library', action='store_true', help='仅完整新库检查单卡时段后缀，旧库和增量包不用')
    args = parser.parse_args()
    path = args.scenes
    try:
        cards = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_unique_fields)
        report = validate_scenes(cards, new_library=args.new_library)
    except (OSError, ValueError) as exc:
        report = {'ok': False, 'errors': [{'code': 'input', 'message': str(exc)}],
                  'warnings': [], 'card_count': 0}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
