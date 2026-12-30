"""只读检查连续剧情的时间、可见光线及场景引用。疑点留给作者结合剧情核实。"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

# 只剥离独立的时段后缀。保留“夜市”“暮春客栈”、门牌号和战损等实际状态。
PERIODS = {
    '清晨': ('清晨', '早晨', '黎明', '破晓', '拂晓', '晨曦'),
    '上午': ('上午', '早上'),
    '正午': ('正午', '中午', '午时'),
    '下午': ('下午', '午后'),
    '白天': ('白天', '日间', '白昼', '日景', '日'),
    '傍晚': ('傍晚', '黄昏', '日暮', '暮色', '日落时分', '薄暮'),
    '夜晚': ('夜晚', '晚上', '夜里', '夜间', '夜景', '入夜', '夜'),
    '深夜': ('深夜', '夜深', '午夜', '半夜', '子夜', '夜半', '凌晨', '寅时'),
}
CANON = {token: key for key, words in PERIODS.items() for token in words}
SUFFIX = re.compile(r'[（(]\s*([^()（）]+?)\s*[）)]$')
FLASH = re.compile(r'[（(](?:闪回|回忆)[）)]')
INTERIOR = re.compile(r'^(?:内|外)\s+')
VEHICLE_CABIN = re.compile(
    r'车厢|(?:轿车|汽车|出租车|网约车|私家车|商务车|越野车|面包车|公交车|大巴车?|巴士|客车|货车|卡车|房车|跑车|保姆车|吉普车|专车|警车|救护车|马车|牛车|驴车|兽车|战车)'
    r'(?:车厢|车内|内部|内|里|驾驶室|后座|后排)?$|(?:^|[^修候停洗租买售卖])(?:车内|驾驶室|副驾驶|车后座|车后排)$'
)
SINGLE_SHOT_EXEMPT = re.compile(
    r'电梯(?:轿厢|内|内部|里)?$|'
    r'(?:高空|半空|半空中|高空中|上空|云层上空|云海高空|云海上空)$|'
    r'(?:试衣间|更衣隔间|洗手间隔间|厕所隔间|卫生间隔间|公厕隔间|小?玄关|入户玄关|楼梯间|消防通道|狭窄?(?:楼道|过道|走廊)|楼道)(?:内|内部)?$|'
    r'(?:视频对端|视频小窗|地点不明|位置不明|未知地点|某处局部)'
)
REMOTE_CALL_RE = re.compile(r'电话|仅声音|语音通话|远程通话|传音|对讲')
DANMAKU_CUTAWAY_RE = re.compile(r'弹幕|热评|评论区|刷屏|看直播|直播间|网友|看手机.{0,8}念')
TIME_WORD = re.compile('|'.join(map(re.escape, sorted((k for k in CANON if len(k) > 1), key=len, reverse=True))))


def split_location(name: str) -> tuple[str, str]:
    """返回地点和卡名中的原时段。调用者决定是否保留内外景前缀。"""
    base = FLASH.sub('', name).strip()
    match = SUFFIX.search(base)
    if match and match[1] in CANON:
        return base[:match.start()].rstrip(), match[1]
    return base, ''


def normalized(name):
    return ''.join(unicodedata.normalize('NFKC', name).casefold().split())


def light_group(time):
    if not time:
        return ''
    if time in ('夜晚', '深夜'):
        return '夜晚'
    return '傍晚' if time == '傍晚' else '白天'


def compatible(label, time):
    """白天卡覆盖清晨至下午，夜晚卡覆盖深夜。精确时段另行核对。"""
    return not (label and time) or label == time or label == light_group(time) or time == light_group(label)


def build_catalog(source):
    """同时接受三字段场景数组和工程 locations.json，不修改资产库。"""
    if source is None:
        return None
    rows = source.get('locations') if isinstance(source, dict) else source
    if not isinstance(rows, list):
        raise ValueError('场景库须为场景数组或含 locations 数组的工程文件。')
    names, bases = defaultdict(list), defaultdict(list)
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name'].strip():
            raise ValueError(f'场景库第 {i} 条缺少有效名称。')
        name = row['name'].strip()
        alias = row.get('aliases', row.get('alias', ''))
        if not isinstance(alias, str):
            raise ValueError(f'场景库第 {i} 条的别名须为字符串。')
        for key in {normalized(x) for x in [name, *re.split('[,，]', alias)] if x.strip()}:
            names[key].append(name)
        bases[normalized(split_location(name)[0])].append(name)
    return names, bases


# 区分叙事跳时、地点字卡和同时发生的异地动作。对白里的计划不当成时间证据。
GAP = re.compile(
    r'次日|次晨|翌日|翌晨|隔日|隔天|当晚|当夜|当天夜里|第二天|第二日|次年|来年|多年[前后]|'
    r'第[一二三四五六七八九十\d]+[日天年]|(?:[零一两二三四五六七八九十百千万半数几多\d]+|片|稍)'
    r'(?:个)?(?:分钟|时辰|小时|刻钟|日|天|月|年|周|夜|刻|一会儿)?(?:以|之)?[前后]|'
    r'稍后|天亮后|入夜后|日落后|夜幕降临|时间[流推]逝|回到现实|闪回|回到当下|翌年')
SHOWN = re.compile(
    r'天色(?:已|渐|逐渐|慢慢|渐渐|终于)*(?:暗下|黑了|亮了|大亮|放亮|入夜|转暗|转黑)|'
    r'夜幕(?:已|渐渐|缓缓)?降临|夜已深|夜深了|天亮了|天黑了|次日|翌日|隔天|'
    r'天边(?:渐渐)?泛起鱼肚白|从.{0,6}(?:清晨|早上|白天|上午).{0,6}(?:到|至).{0,3}(?:夜晚|傍晚|深夜)|'
    r'天色已晚|入夜时分|天已黑|一夜过去|夜色渐深|日落西山|(?:转眼|一晃|不觉间).{0,4}[日年月天]过去|(?:数|几|一|两|三|半)(?:个)?(?:时辰|小时|日|月|年)后')
SIMULATED = re.compile(r'(?:模拟|投影|天幕|光幕|幻象|幻景|人造|映像|画中|幕布|屏幕).{0,12}(?:晚霞|暮霞|夜幕|日落|月色|日出|白昼|暮色|太阳|星空|夜色|夕阳)')
SPECIAL = re.compile(r'洞天|幻境|梦境|秘境|识海|意识空间|系统空间|镜中世界|记忆空间|虚拟空间|幻象空间')
DARK = re.compile(r'月光(?!石|珠|灯|阵|草|符|剑|镜|宝)|月华|夜幕|星斗满天|夜色|皓月|明月高悬|月色|繁星满天|深夜')
TWILIGHT = re.compile(r'暮色|暮光|落日|晚霞|夕阳|夕照|黄昏|夕光|残阳|日落')
SUN = re.compile(r'日光(?!灯|石|珠)|阳光|烈日|暖阳|晴空朗日|艳阳|晨光|晨曦|骄阳')
DIMMING = re.compile(r'斜阳渐沉|天色(?:渐|转)暗|日光微敛|日光渐暗|暮色渐浓')
CROSS = re.compile(r'同一时刻|与此同时|同一时间|同时[，,]|就在这时|紧接着|话音[未刚]落|话音一落|下一瞬|一转身|刚一|刚才|立刻|随即|接着|应声')
WEATHER = re.compile(r'大雪|暴雪|鹅毛大雪|暴雨|大雨倾盆|瓢泼大雨|晴空万里|烈日当空|万里无云')


def period(value):
    value = value.strip()
    # “当晚深夜”取更具体的“深夜”。场景名称不参与此处判断。
    if value in CANON:
        return CANON[value]
    hits = TIME_WORD.findall(value)
    return CANON[hits[-1]] if hits else ''


def natural_light(text):
    if SIMULATED.search(text):
        return ''
    if TWILIGHT.search(text):
        return '傍晚'
    if DARK.search(text):
        return '夜晚'
    if SUN.search(text):
        return '白天'
    return ''


def weather(text):
    m = WEATHER.search(text)
    if not m:
        return ''
    return '雪' if '雪' in m[0] else '雨' if '雨' in m[0] else '晴'


class Continuity:
    """按剧情场次扫描，panel_index 包含字卡，record_index 只数剧情。"""

    def __init__(self, scenes=None, no_sun_moon=()):
        self.catalog = build_catalog(scenes)
        self.previous = None
        self.pending = ''
        self.issues = []
        self.links = []
        self.backgrounds = {}
        self.base_counts = defaultdict(int)
        self.deferred_exempt = defaultdict(list)
        if isinstance(no_sun_moon, str):
            no_sun_moon = [no_sun_moon]
        if not all(isinstance(t, str) and t.strip() for t in no_sun_moon):
            raise ValueError('无日月空间需提供可辨识的地点名称。')
        self.no_sun_moon = tuple(t.strip() for t in no_sun_moon)

    def transition(self, text):
        self.pending = text.strip()

    def scene(self, panel, record, sc_line, env_line, location, environment, body, participants=''):
        card, self.pending = self.pending, ''
        name = INTERIOR.sub('', FLASH.sub('', location)).strip()
        base, suffix = split_location(name)
        norm_base = normalized(base)
        self.base_counts[norm_base] += 1
        slots = re.split(r'[｜|]', environment)
        raw = slots[1].strip() if len(slots) >= 3 else ''
        light = slots[-1].strip()
        now = period(raw)
        past = self.previous
        flash = bool(FLASH.search(location))
        moves = [re.sub(r'“[^”]*”|"[^"]*"', '', row[1:].strip()) for row in body if row.startswith('▲')]
        first = moves[0] if moves else ''
        last = moves[-1] if moves else ''
        scene = dict(base=base, name=name, flash=flash, time=now, light=light, last=last,
                     panel=panel, record=record, line=env_line, location=location,
                     key=split_location(location)[0], suffix=suffix)
        self.previous = scene

        def issue(code, message, pair=False, at=None):
            entry = dict(code=code, line=at or env_line, panel_index=panel, record_index=record,
                         scene=name, time=raw)
            label = f'第{panel}条（R{record}）'
            if pair and past:
                entry.update(previous_panel_index=past['panel'], previous_record_index=past['record'],
                             previous_scene=past['name'], previous_time=past['time'])
                label = f"第{past['panel']}→{panel}条（R{past['record']}→R{record}）"
            self.issues.append(dict(entry, level='review', message=label+'，'+message))

        if any(token in base for token in self.no_sun_moon):
            for detail in [light, *moves]:
                if not SIMULATED.search(detail) and re.search(
                        '月华|月色|皓月|明月高悬|月光(?!石|珠|灯|阵|草|符|剑|镜|宝)|阳光|烈日|暖阳|夕阳|斜阳|日光(?!灯|石|珠)|日出|日落|骄阳', detail):
                    issue('space_light_review', f'已确认“{base}”没有日月，请核对自然光描写“{detail[:36]}”。')
                    break
        chosen = ''
        if self.catalog is not None:
            names, bases = self.catalog
            direct = names.get(normalized(name), [])
            options = bases.get(normalized(base), [])
            if len(direct) > 1:
                issue('scene_asset_ambiguous', f'“{name}”命中多张卡，请核对名称与别名。', at=sc_line)
            elif direct:
                chosen = direct[0]
            elif not options and VEHICLE_CABIN.search(base):
                pass
            elif not options and (SINGLE_SHOT_EXEMPT.search(base) or
                                  REMOTE_CALL_RE.search(participants + '\n' + '\n'.join(body)) or
                                  DANMAKU_CUTAWAY_RE.search(participants + '\n' + '\n'.join(body))):
                msg = (f'没有找到“{name}”，请核实实际引用。' if suffix
                       else f'场景库中没有“{name}”（该空间已跨场多次出现；若非临时接电话对端背景且已满两镜，请核实补建场景卡）。')
                entry = dict(code='scene_asset_missing', line=sc_line, panel_index=panel,
                             record_index=record, scene=name, time=raw, level='review',
                             message=f'第{panel}条（R{record}），{msg}')
                if self.base_counts[norm_base] == 1:
                    self.deferred_exempt[norm_base].append(entry)
                else:
                    self.issues.extend(self.deferred_exempt.pop(norm_base, ()))
                    self.issues.append(entry)
            elif suffix:
                hint = '。已有“'+'、'.join(options)+'”' if options else ''
                issue('scene_asset_missing', f'没有找到“{name}”{hint}，请核实实际引用。', at=sc_line)
            elif not options:
                issue('scene_asset_missing', f'场景库中没有“{name}”，请核实实际入画地点。', at=sc_line)
            else:
                fits = [x for x in options if compatible(CANON.get(split_location(x)[1]), now)]
                if len(fits) == 1:
                    chosen = fits[0]
                elif len(options) == 1 and SIMULATED.search(light):
                    chosen = options[0]
                else:
                    issue('scene_asset_ambiguous' if fits else 'scene_asset_time',
                          '请按现场光线核对已有卡“'+'、'.join(options)+'”，不得自动挂图或补建。', at=sc_line)
            self.links.append(dict(panel_index=panel, record_index=record, location=base,
                                   time=raw, light=light, reference=name, matched=chosen or None))
        label_time = CANON.get(suffix, '')
        stored_time = CANON.get(split_location(chosen)[1], '')
        simulated = bool(SIMULATED.search(light))
        if not simulated and not compatible(label_time, now):
            issue('scene_time_mismatch', f'场景名标“{suffix}”，环境标“{raw}”。核对旧卡光线与剧情时间。', at=sc_line)
        elif not simulated and not compatible(stored_time, now):
            issue('scene_asset_time', f'场景库命中“{chosen}”，请核对与“{raw}”是否相符。', at=sc_line)
        visible = natural_light(light)
        if now and visible and light_group(now) != visible:
            issue('scene_light_mismatch', f'“{raw}”与“{light}”的光线可能不一致。核对实际光源。')
        # 有跳时依据仍需核对能否复用原图。只有已给出资产库并匹配到同一张卡时才检查。
        if chosen and not simulated and visible and visible == light_group(now):
            key = normalized(chosen)
            saved = self.backgrounds.get(key)
            if saved and saved[0] != visible:
                issue('scene_asset_lighting', f'与第{saved[1]}条共用“{chosen}”，但分别出现“{saved[2]}”和“{light}”。请看图核对，整体光照差异大时必须分卡。')
            self.backgrounds[key] = (visible, panel, light)
        clock = re.split('[，,、·]', card)[0] if card else ''
        card_time = period(clock) if (clock in CANON or GAP.search(clock) or
                                      re.match(r'^(?:当日|当天|那天|今天|当晚|当夜|同日|此日)', clock)) else ''
        if clock in ('当晚', '当夜'):
            card_time = '夜晚'
        if card and not re.search(r'闪回|回到现实|回到当下', card):
            explicit = card_time
            if explicit and not compatible(explicit, now) and not SPECIAL.search(base):
                issue('card_time_mismatch', f'前一条字卡“{card}”与当前时段“{raw}”不符。')
        if not past or past['panel'] + (2 if card else 1) != panel or past['flash'] != flash:
            return
        if flash and any(re.search(r'（心声[，,][^）]+）[：:].{0,100}(?:上个月|上回|那一年|那年|次年|后来|去年|几年前|[一二三四五六七八九十两0-9]+年[前后])', row) for row in body):
            return
        same = scene['key'] == past['key']
        # 有时间证据才中断继承，单纯地点字卡、同一时刻不能掩盖跳时。
        if GAP.search(card) or GAP.search(raw) or SHOWN.search(first) or SHOWN.search(past['last']):
            return
        if card_time and not CROSS.search(card):
            return
        # 独立空间的天幕、投影或灵光可能和外界不同；同一空间内部仍检查。
        def world(place):
            m = SPECIAL.search(place)
            return m[0] if m else next((x for x in self.no_sun_moon if x in place), '')
        if not same and world(base) != world(past['base']):
            return
        before = past['time']
        explicit_link = same or bool(CROSS.search(card+' '+first)) or bool(re.search(
            '话音未落|话音刚落|随即|立刻|紧接着|马上|应声|刚[进出到]|[？?][”"]?$', past['last'][-24:]))
        connected = explicit_link or (past['base'][:3] == base[:3] and len(base) >= 4 and len(past['base']) >= 4)
        if now and before and now != before and (connected or not compatible(before, now)):
            reason = '连续动作或问答沿用原时段。' if explicit_link else '地点已变，核对是否另起一段戏。'
            issue('time_continuity', f'从“{before}”转到“{raw}”，请核对时间依据。'+reason, True)
            if not explicit_link:
                self.issues[-1]['level'] = 'context'
        if not same:
            return
        a, b = weather(past['light']), weather(light)
        if a and b and a != b and not re.search('转晴|放晴|雨停|雪停|骤然|忽然|突然|转眼', first+past['last']+light):
            issue('weather_continuity', f'天气从{a}变为{b}，核对上一条末拍与本条首拍。', True)
        if now == before:
            old = natural_light(past['light'])
            if ((old and visible and old != visible) or
                    (DIMMING.search(light) and not DIMMING.search(past['light'])) or
                    (past['suffix'] and suffix and light_group(CANON[past['suffix']]) != light_group(label_time))):
                issue('light_continuity', '同一地点的背景光或卡片版本发生变化，请核对是否有可见原因。', True)

    def report(self):
        return dict(needs_review=bool(self.issues), issue_count=len(self.issues),
                    context_count=sum(z['level']=='context' for z in self.issues),
                    issues=self.issues, catalog_checked=self.catalog is not None,
                    matches=self.links)
