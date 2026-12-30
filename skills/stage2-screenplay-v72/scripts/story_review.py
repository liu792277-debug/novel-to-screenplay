"""只读审稿定位。按正文净字数定位原行，情节与情感效果留给编剧判断。"""
from __future__ import annotations

import re
from bisect import bisect_left

from scene_volume import META, SPEECH, UNITS

_CHAPTER = re.compile(
    r'^(?:#{1,6}\s*)?第[零〇一二三四五六七八九十百千万两0-9]+[章节回卷](?=$|\W)'
)
_CHAPTER_SEP = '_::~CHAPTER::~_'
_RECORD_SEP = '_::~RECORD::~_'
# 交界值保留两个参考。单位为一章中的主事与叙事场景，不是视频 RECORD 数。
_BANDS = (
    ((800, 1500), (1, 1), (1, 2)),
    ((1500, 3000), (1, 2), (2, 3)),
    ((3000, 5000), (2, 3), (3, 5)),
)

# 只查第一句话中的线索，不根据几个词断言开头无效。
_OPENINGS = (
    ('weather', re.compile(
        r'天气|晴空|万里无云|阳光|晨光|朝阳|夕阳|蓝天|晴朗|风和日丽|阴沉|乌云|'
        r'微风|凉风|春风|秋风|寒风|细雨|小雨|大雨|暴雨|雨丝|雨点|雨声|下着?[雨雪]|雪花|大雪'
    ), '天气描写是否马上影响人物的选择或处境？'),
    ('routine', re.compile(
        r'起床|起了床|醒来|睁开(?:了)?(?:双)?眼|刷牙|洗脸|洗漱|穿衣|叠被|梳头|洗衣服|'
        r'(?:做|买|吃|喝|准备)(?:了|完|着|过)?(?:早饭|早餐|稀饭|豆浆|早茶|咖啡)|'
        r'如往常一样|像往常一样|照例|日复一日'
    ), '日常动作是否引出眼前的问题？如有直接后果，保留动作。'),
    ('recap', re.compile(
        r'前情(?:提要|回顾)|上回(?:书)?说到|上次说到|书接上回|回顾(?:一下)?(?:前情|上[章集])|'
        r'上一?[章集]回顾|前文(?:说到|提到|讲到)|话接上回|'
        r'上一?[章集回](?:中|里|讲到|说到|提到|我们)|还记得上一?[章集]'
    ), '回顾是否重复前文？只保留理解当下反应需要的信息。'),
    ('background', re.compile(
        r'(?:先|首先|下面|让我们)(?:来|给大家)?(?:介绍|讲解|交代)(?:一下)?.{0,24}(?:背景|设定|来历|历史)|'
        r'很久很久以前|自古以来|众所周知|故事发生在|在这个.{0,14}的世界[里中]|'
        r'这是一个.{0,18}(?:世界|时代|王朝|大陆)|世界观|背景设定|分为.{0,10}(?:境界|等级|阶层)|'
        r'出生(?:在|于).{0,12}(?:家庭|世家|村庄)'
    ), '这些背景是否都需要先讲？可否让人物眼前的遭遇带出必要信息？'),
    ('greeting', re.compile(
        r'^(?:.{0,8}[，,！!：:]\s*)?(?:你们好|大家好|你好|您好|早上好|早安|早啊|'
        r'好久不见|最近怎么样|最近如何|吃了[吗没]|吃过饭了?[吗没]|辛苦了)(?=$|[啊呀哇呢，,。！？!?\s])|'
        r'互相寒暄|寒暄了几句'
    ), '寒暄是在试探、拖延，还是可以直接切到关键问答？'),
    ('explanation', re.compile(
        r'这是因为.{0,45}(?:所以|然后)|之所以.{0,45}(?:是因为|原因在于)|因为.{1,48}所以|首先.{1,45}(?:其次|然后|再者)|'
        r'简单来说|换句话说|也就是说|事情的起因是|(?:需要|必须|有必要)先说明|先解释一下'
    ), '解释里有几层意思？哪些可以等到人物追问时再说？'),
)
# 天气、日常、招呼可能本身就是险情的起点。只看紧邻的反应，避免远处情节掩盖首句。
_URGENCY = re.compile(
    r'救命|快跑|快走|快躲|住手|别动|报警|求救|警报|危险|紧急|出事|来不及|倒计时|'
    r'冲垮|冲断|冲走|淹|洪水|发大水|山洪|塌|滑坡|决堤|泥石流|封路|受困|被困|'
    r'撞|爆炸|断电|停电|起火|着火|浓烟|坠|昏倒|晕倒|倒地|失踪|不见了|消失|'
    r'没气了|没了呼吸|猝死|失联|失火|呼救|车祸|昏迷|催债|断了气|闯入|断了.{0,4}退路|'
    r'血|中毒|刀|枪|劫持|威胁|追杀|求饶|破门|砸门|冲进|抢走|欠债'
)
_END_SENTENCE = re.compile(r'[。！？!?…]+')


def _flags(rows):
    number, first = rows[0]
    sentence = _END_SENTENCE.split(first[:160], maxsplit=1)[0].lstrip('“"「『‘ ')
    nearby = '\n'.join(body[:240] for _, body in rows[:2])[:240]
    context = re.split(r'[。！？!?…\n]+', nearby, maxsplit=2)
    urgent = _URGENCY.search(''.join(context[:2]))
    return [
        {'code': code, 'line': number, 'message': message}
        for code, pattern, message in _OPENINGS
        if not (urgent and code in ('weather', 'routine', 'greeting')) and pattern.search(sentence)
    ]


def _unit(rows, index, chapter):
    """向上取整到一个净字，再定位包含该字的原文行。摘录从两端各取至多 64 字符。"""
    ends = []
    size = 0
    for _, body in rows:
        size += len(UNITS.findall(body))
        ends.append(size)

    def line_at(position):
        # 只有省略号的独立发声仍占一个剧情编号，但没有可定位的净字。
        return rows[bisect_left(ends, position)][0] if size else rows[0][0]

    # 两端摘录保留原句的标点，不把整段长行写进报告。
    opening = {
        'start_line': rows[0][0],
        'end_line': line_at((size + 4) // 5),
        'excerpt': rows[0][1][:64],
    }
    ending = {
        'start_line': line_at(size - (size + 9) // 10 + 1),
        'inner_start_line': line_at(size - (size + 19) // 20 + 1),
        'end_line': rows[-1][0],
        'excerpt': rows[-1][1][-64:],
    }
    unit = dict(index=index, body_chars=size, opening=opening, ending=ending, flags=_flags(rows))
    if chapter:
        unit['reference'] = [
            dict(chars=list(bounds), events=list(events), scenes=list(scenes))
            for bounds, events, scenes in _BANDS if bounds[0] <= size <= bounds[1]
        ]
    return unit


def _review(text, chapter):
    lines = text.removeprefix('\ufeff').splitlines()
    units = []
    rows = []
    unit_index = 0
    has_scene = False

    def flush():
        nonlocal unit_index, has_scene
        # 无正文的场仍占用原场号，独立字卡与空分隔块不占。只为有正文的场生成摘录。
        if rows or has_scene:
            unit_index += 1
        if rows:
            units.append(_unit(rows, unit_index, chapter))
            rows.clear()
        has_scene = False

    for number, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line:
            continue
        if chapter:
            if line == _CHAPTER_SEP or _CHAPTER.match(line):
                flush()
                continue
            body = line
        else:
            if line == _RECORD_SEP:
                flush()
                continue
            if not line.startswith(('画面文字【', '_::~')):
                has_scene = True
            if line.startswith(META):
                continue
            if line.startswith('▲'):
                body = line[1:].strip()
            else:
                speech = SPEECH.fullmatch(line)
                if not speech:
                    continue
                body = speech.group(1).strip()
        if body and (not chapter or UNITS.search(body)):
            rows.append((number, body))
    flush()
    return {
        'unit_type': 'chapter' if chapter else 'scene',
        'units': units,
        'note': '原文行号从 1 起。开头取前 20%，结尾取末 10%，inner_start_line 标出末 5% 起点。'
                '提示仅供人工核对，请对照原文检查人物目标、转折与末尾的情绪变化。',
    }


def review_chapters(text: str) -> dict:
    """分章定位小说正文，保留边界字数两侧的容量建议。"""
    return _review(text, chapter=True)


def review_scenes(text: str) -> dict:
    """分场定位 V72 画面和发声。独立转场不占剧情编号。"""
    return _review(text, chapter=False)
