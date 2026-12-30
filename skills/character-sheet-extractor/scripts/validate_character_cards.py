#!/usr/bin/env python3
"""Read-only character card checks. All indices in the JSON report start at 1."""
import argparse
import json
from pathlib import Path
import re
import sys


# 只核对视觉正文中的风格指令，保留物件上的引文、声线及具体形制。
STYLE_HINT = re.compile(
    r'画风|遵循前置提示词|风格待定|风格由用户|风格后期|超写实|电影级光影|渲染(?:风格|引擎)|(?:UE\s*5|虚幻引擎|PBR|Octane|Blender)(?![a-z])|'
    r'(?:2D|3D|三维|二维)\s*(?:动漫|动画|卡通|渲染|建模|CG|风格)|'
    r'写实(?:动物|人物|风|质感|主义)|真人质感|(?:国漫|日漫|韩漫|动漫|卡通|二次元|油画|水墨|水彩|素描|电影级|像素|插画|摄影|3D|2D|Q版|CG|手绘|漫画|古风插画)(?:风|效果|质感)|'
    r'(?:^|[，,。；、\s])(?:写实|二次元|国漫|动漫|卡通|3D|2D|CG|超写实|8K|4K)(?=[，,。；、\s]|$)', re.I)


def contains_style_hint(visual):
    return STYLE_HINT.search(re.sub(r'“[^”]*”|《[^》]*》|「[^」]*」', '', visual))


FIELDS = {"name", "aliases", "description"}
# Match complete aliases only. A role may legitimately have a title as its name.
GENERIC_ALIASES = frozenset("""
    我们 咱们 你们 您们 他们 她们 它们 自己 本人 对方 大家 众人 人家
    爸爸 妈妈 父亲 母亲 爹爹 娘亲 爷爷 奶奶 祖父 祖母 外公 外婆 姥爷 姥姥 公公 婆婆
    哥哥 姐姐 弟弟 妹妹 大哥 大姐 大嫂 嫂子 姐夫 妹夫 老公 老婆 丈夫 妻子 媳妇 儿子 女儿
    叔叔 阿姨 大叔 大伯 伯伯 伯母 婶婶 婶子 堂叔 姑姑 姑父 舅舅 舅妈 兄弟 姐妹
    师父 师傅 徒弟 师兄 师姐 师弟 师妹 父皇 母后 皇兄 二弟
    老板 老板娘 队长 主任 经理 总裁 司机 医生 大夫 护士 老师 同学 先生 女士 小姐 美女 帅哥
    掌柜 管家 陛下 娘娘 殿下 将军 老臣 老夫
""".split())
BRACKETS = str.maketrans("()", "（）")
EVIDENCE_TYPES = {
    "visible", "voice", "photo", "memory", "explicit", "animal", "bird",
    "spirit", "crowd", "mention",
}
# 仅处理声线短语，不改变姓名中的年龄阶段或原稿内容。
VOICE_AGE = re.compile(r'(?:约|年约)?[\d零〇一二两三四五六七八九十百千]+(?:多|余|周)?\s*[岁歲](?:左右|上下)?')


def voice_text(value):
    return VOICE_AGE.sub('', value).strip(' ，,、：:；;+-—·\t')


VOICE_MARKER = "配音音色为"
# Age digits count individually. A locked line is compared literally, not normalized.
VOICE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002ee5f\U00030000-\U000323af]+")
SUFFIX = re.compile(r"(?:（([^（）]+)）|\(([^()]+)\))$")
AGE = re.compile(
    r"婴儿|婴幼儿|幼儿|幼年|幼时|孩童|儿童|童年|小时候|儿时|少年(?!宫)|少女|少时|"
    r"青少[年女]|青年|年轻|成年|壮年|中年|老年(?!活动中心)|年迈|暮年|晚年|"
    r"[0-9零〇一二两三四五六七八九十百]+(?:多|余)?岁"
)
ANIMAL_START = {
    "animal": "纯白干净背景，动物全身自然站姿设定图",
    "bird": "纯白干净背景，动物全身自然停落姿态设定图",
}
# No guesses from substrings such as “猫” in “猫叔”. Evidence overrides name clues.
COMMON = re.compile(
    r"(?:[一二两三四五六七八九十几数多]+[只条匹头])?"
    r"(?:(?P<bird>麻雀|树麻雀|山雀|燕子|家燕|喜鹊|小麻雀|斑鸠|鸽子|白鸽)|"
    r"芦花鸡|公鸡|母鸡|小鸡|鸡|鸭子|鹅|姜黄猫|三花猫|橘猫|黄猫|白猫|黑猫|"
    r"狸花猫|小猫|猫|家猫|小狗|大黄狗|黄狗|黑狗|狗|柴犬|土狗|老黄牛|黄牛|水牛|马|兔子)"
)
NON_ORDINARY = re.compile(
    r"单人全身正面自然站姿|男子|女子|男人|女人|男孩|女孩|男生|女生|人类|绰号|外号|"
    r"系统精灵|精灵形态|灵兽|神兽|妖兽|妖怪|猫妖|化形|拟人化|机械兽|虚拟助手"
)
CONTACT = re.compile(
    r"(?:落地|触地|着地|贴地|踏地|踩地|抓地|撑地|接地|伏地|蹲地|足下接触影)|"
    r"(?:足|脚|爪|趾|掌|立|站|停|栖|踩|抓|握|扣|踏|贴|落|蹲|压|抵|接触)"
    r"[^。；，\n]{0,14}(?:地面|平面|地上|砖面|石面|石板|墙顶|墙头|墙沿|台面|屋檐|"
    r"台阶|树枝|枝头|枝干|横枝|枝条|木枝|细枝|树杈|栖木|木杆|木桩|栏杆|栖杆|栖枝|树梢|支撑面)|"
    r"(?:地面|树枝|枝条|栖木)[^。；，\n]{0,8}(?:接触|相接|贴合|相触|承托)"
)
FLOATING = re.compile(
    r"悬浮|悬空|飘浮|漂浮|浮空|浮在空中|腾空|跃起|跳起|离地|凌空|升空|飞起|飞翔|"
    r"飞行|展翅高飞|振翅起飞|半空|灵光|灵体|光环|发光粒子|法阵|"
    r"(?P<no_contact>(?:不|没|没有|未)(?:与地面|和地面)?"
    r"(?:着地|落地|触地|接触地面|接触地板|碰到地面|踩在地面|接触树枝))"
)
NEGATED_POSE = re.compile(
    r"(?:没有|不会|不含|不带|避免|禁止|严禁|不|未|没|无|非|勿)"
    r"(?:出现|呈现|产生|带有|存在|使用|处于|显示|做出|见|在)?(?:任何|丝毫|明显|一点|半点)?\s*$"
)


def _pose_terms(visual):
    """Find an asserted pose even after a negated one. Negated contact is still invalid."""
    denied = None
    for match in FLOATING.finditer(visual):
        if match.lastgroup == "no_contact":
            return match, denied
        if NEGATED_POSE.search(visual[:match.start()]) or (
                denied and re.fullmatch(r"\s*(?:、|或|及|和|与)\s*", visual[denied.end():match.start()])):
            denied = match
        else:
            return match, denied
    return None, denied


def _voice_key(name):
    """Drop wardrobe suffixes, stopping before any explicit life stage."""
    while True:
        match = SUFFIX.search(name)
        if not match or AGE.search(match.group()) or match.start() == 0:
            return name
        name = name[:match.start()].rstrip()


def _infer_kind(name, desc):
    match = COMMON.fullmatch(_voice_key(name))
    if not match or NON_ORDINARY.search(desc):
        return None
    return "bird" if match.group("bird") else "animal"


def _issue(code, message, name=None, index=None):
    item = {"code": code, "message": message}
    if name is not None:
        item["name"] = name
    if index is not None:
        item["index"] = index
    return item


def _mapping(obj, label, errors):
    if obj is None:
        return {}
    if not isinstance(obj, dict):
        errors.append(_issue(label + "_format", "须为按角色名索引的 JSON 对象"))
        return {}
    result = {}
    for name, value in obj.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(value, str) or not value.strip():
            errors.append(_issue(label + "_entry", "角色名和对应值须为非空字符串"))
        elif label == "evidence" and value not in EVIDENCE_TYPES:
            errors.append(_issue("unknown_evidence", "未知证据类型 " + value, name))
        else:
            result[name] = value
    return result


def validate_character_cards(cards, evidence=None, voices=None):
    """Validate parsed JSON. No evidence means no assertions about character selection."""
    errors, warnings = [], []
    report = {"ok": False, "errors": errors, "warnings": warnings}
    if not isinstance(cards, list):
        errors.append(_issue("cards_format", "角色文件顶层须为数组"))
        return report
    kinds = _mapping(evidence, "evidence", errors)
    locked = _mapping(voices, "voices", errors)
    for actor, raw in locked.items():
        locked[actor] = voice_text(raw)
        if not locked[actor]:
            errors.append(_issue("voices_entry", "旧档案缺少具体音色，请核对 04 角色档案", actor))
    names, matched = set(), set()
    tokens, first_voice = {}, {}
    for i, card in enumerate(cards, 1):
        if not isinstance(card, dict) or set(card) != FIELDS or any(
                not isinstance(v, str) for v in card.values()):
            errors.append(_issue("fields", "每张卡只能有 name、aliases、description 三个字符串字段", index=i))
            continue
        name, aliases, desc = (card[key] for key in ("name", "aliases", "description"))

        def issue(code, msg):
            return _issue(code, msg, name, i)

        if not name.strip() or name != name.strip() or "," in name or "，" in name:
            errors.append(issue("invalid_name", "名称不可为空、带首尾空格或含逗号"))
            continue
        names.add(name)
        parts = [a.strip() for a in aliases.split(",")] if aliases else []
        if re.search(r"[，、；;\r\n]", aliases) or "" in parts:
            errors.append(issue("invalid_aliases", "别名用英文逗号分隔，留空时填空字符串"))
        for alias in parts:
            if len(alias) == 1 or alias in GENERIC_ALIASES:
                errors.append(issue("generic_alias", f"别名“{alias}”是单字、代词或通用称呼，请保留专属别称或留空"))
        for token in [name] + [a for a in parts if a]:
            # Only compare canonical forms. Leave source names and locked voice text untouched.
            key = re.sub(r"\s*([（）])\s*", r"\1", token.translate(BRACKETS))
            if key in tokens:
                errors.append(issue("duplicate_token", f"名称或别名“{token}”与第{tokens[key]}项重复"))
            else:
                tokens[key] = i

        kind = kinds.get(name) if evidence is not None else _infer_kind(name, desc)
        if evidence is not None and name not in kinds:
            errors.append(issue("not_in_evidence", "本批证据中没有此卡"))
        elif kind == "mention":
            errors.append(issue("mention_only", "证据仅为提及，不应独立建卡"))

        body, marker, tail = desc.rpartition(VOICE_MARKER)
        visual = body if marker else desc
        if not re.search(r"[^\W\d_]", visual):
            errors.append(issue("missing_visual", "须在配音音色句之前写明角色的视觉形象"))
        if contains_style_hint(visual):
            errors.append(issue("image_style", "请去掉生图风格或渲染指令，保留形象、构图和固定声线。"))
        if kind in ANIMAL_START:
            if not visual.startswith(ANIMAL_START[kind]):
                errors.append(issue("animal_start", "开头应为“" + ANIMAL_START[kind] + "”"))
            if not CONTACT.search(visual):
                errors.append(issue("animal_contact", "须明确足爪与地面或停落处的接触"))
            bad, denied = _pose_terms(visual)
            if bad:
                errors.append(issue("animal_pose", "普通动物设定图不应出现“" + bad.group() + "”"))
            elif denied:
                warnings.append(issue("animal_negative_prompt",
                                      f"“{denied.group()}”出现在否定描述中，建议只写足爪接触和自然姿态"))

        base = _voice_key(name)
        matched.update((name, base))
        if (not marker or not tail.endswith("。") or not tail[:-1].strip()
                or re.search(r"[。！？\r\n]", tail[:-1]) or VOICE_MARKER in body):
            errors.append(issue("voice_suffix", "末尾须为唯一的“配音音色为……。”句"))
            continue
        voice = tail[:-1]
        if VOICE_AGE.search(voice):
            errors.append(issue("voice_age", "音色中请去掉具体岁数，例如“沉稳清朗男声”。"))
        expected = locked.get(name, locked.get(base))
        if name != base and name in locked and base in locked and locked[name] != locked[base]:
            errors.append(issue("conflicting_locks", "04 角色档案中主卡和同龄造型的固定声线不一致"))
        if expected is not None and voice != expected:
            errors.append(issue("voice_mismatch", f"须逐字沿用 04 角色档案中的“{expected}”，当前为“{voice}”"))
        if expected is None and not VOICE.fullmatch(voice):
            errors.append(issue("voice_format", "音色只写汉字，不加具体岁数"))
        if not 6 <= len(voice) <= 10:
            target = warnings if expected == voice else errors
            target.append(issue("voice_length", f"音色短语为{len(voice)}字，建议6—10字"))
        if first_voice.setdefault(base, voice) != voice:
            errors.append(issue("variant_voice", "同一角色的同龄造型须沿用完全相同的音色"))

    for name, kind in kinds.items():
        if kind != "mention" and name not in names:
            errors.append(_issue("missing_card", "本批证据要求保留该卡", name))
    for name in locked:
        if name not in matched:
            errors.append(_issue("missing_voice_card", "04 角色档案的本批声线表中有角色缺少对应卡片", name))
    report["ok"] = not errors
    return report


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"重复的 JSON 键名 {key}")
        result[key] = value
    return result


def _read(path, mapping=False):
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        if mapping and not isinstance(data, dict):
            raise ValueError("顶层须为 JSON 对象")
        return data
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description="只读校验角色卡、正式稿收录依据和 04 角色档案中的固定声线")
    parser.add_argument("characters", type=Path)
    parser.add_argument("--evidence", type=Path, help="本批完整的角色名到证据类型映射")
    parser.add_argument("--voices", type=Path, help="04 角色档案中本批需逐名核验的标准名到固定声线映射")
    args = parser.parse_args()
    try:
        result = validate_character_cards(
            _read(args.characters), _read(args.evidence, True), _read(args.voices, True))
    except ValueError as exc:
        result = {"ok": False, "errors": [_issue("input_error", str(exc))], "warnings": []}
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
