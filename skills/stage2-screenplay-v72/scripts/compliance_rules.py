#!/usr/bin/env python3
"""Shared compliance lexicons, rare-character checks, and quote-matching utilities for V72."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

# 1. 现实国家、地区、省市与地标核心词库（含网文常见现实代称/别称）
REAL_COUNTRIES_AND_REGIONS = {
    '美国', '美利坚', '漂亮国', '花旗国', '鹰酱', '华盛顿', '纽约', '洛杉矶', '旧金山', '芝加哥', '拉斯维加斯',
    '好莱坞', '硅谷', '华尔街', '五角大楼', '白宫',
    '日本', '东瀛', '樱花国', '扶桑', '脚盆鸡', '东京', '大阪', '京都', '北海道', '秋叶原', '新宿', '银座', '富士山',
    '韩国', '南韩', '棒子国', '泡菜国', '首尔', '汉城', '釜山', '济州岛', '江南区',
    '英国', '英伦', '大不列颠', '日不落', '伦敦', '牛津', '剑桥', '苏格兰',
    '法国', '法兰西', '巴黎', '埃菲尔', '卢浮宫', '戛纳',
    '德国', '德意志', '柏林', '慕尼黑', '法兰克福',
    '俄罗斯', '俄国', '战斗民族', '毛熊', '莫斯科', '圣彼得堡', '西伯利亚',
    '意大利', '罗马', '米兰', '威尼斯', '瑞士', '日内瓦', '苏黎世',
    '加拿大', '温哥华', '多伦多', '澳大利亚', '澳洲', '悉尼', '墨尔本',
    '印度', '阿三', '新德里', '孟买', '泰国', '曼谷', '清迈', '缅甸', '缅北', '越南', '新加坡', '马来西亚', '迪拜',
    '太平洋', '大西洋', '印度洋', '北冰洋', '地中海', '喜马拉雅', '珠穆朗玛', '阿尔卑斯', '亚马逊',
}

REAL_CHINA_PLACES = {
    '北京', '帝都', '燕京', '北平', '上海', '魔都', '沪上', '广州', '羊城', '深圳', '鹏城',
    '香港', '香江', '九龙', '铜锣湾', '澳门', '濠江', '台北', '高雄',
    '天津', '重庆', '山城', '尚庆', '南京', '金陵', '杭州', '西湖', '苏州', '姑苏', '无锡', '宁波', '温州',
    '成都', '蓉城', '武汉', '江城', '西安', '长安', '长沙', '星城', '郑州', '青岛', '济南', '大连', '沈阳',
    '哈尔滨', '冰城', '长春', '福州', '厦门', '鹭岛', '合肥', '南昌', '昆明', '贵阳', '南宁', '海口', '三亚',
    '石家庄', '太原', '呼和浩特', '兰州', '西宁', '银川', '乌鲁木齐', '拉萨', '东莞', '佛山', '珠海', '洛阳', '开封',
    '黑龙江', '吉林', '辽宁', '河北', '山西', '陕西', '山东', '河南', '江苏', '浙江', '安徽', '福建', '江西',
    '湖北', '湖南', '广东', '海南', '四川', '贵州', '云南', '甘肃', '青海', '台湾', '内蒙古', '广西', '西藏', '宁夏', '新疆',
    '朝阳区', '海淀区', '中关村', '陆家嘴', '外滩', '黄浦江', '华强北', '秋名山', '泰山', '黄山', '峨眉山', '少林寺',
    '清华大学', '北京大学', '清北', '复旦大学', '交通大学', '浙江大学', '哈佛大学', '麻省理工', '斯坦福', '耶鲁',
}

# 2. 现实商业品牌、软件平台与网文常见谐音别名
REAL_BRANDS_AND_ALIASES = {
    '微信', '威信', '薇信', '朋友圈', '企鹅号', '钉钉', '飞书',
    '抖音', '抖因', '快手', '微博', '围脖', '小红书', '哔哩哔哩', '小破站', '知乎', '豆瓣', '贴吧',
    '淘宝', '天猫', '拼多多', '拼夕夕', '京东', '闲鱼', '咸鱼', '支付宝', '花呗', '借呗', '美团', '饿了么', '滴滴',
    '百度', '度娘', '谷歌', '油管', '推特', '脸书',
    'iPhone', 'iPad', '苹果手机', '华为', '小米', '特斯拉',
    '奔驰', '宝马', '奥迪', '保时捷', '法拉利', '兰博基尼', '劳斯莱斯', '库里南', '迈巴赫', '宾利', '路虎', '五菱宏光',
    '路易威登', '爱马仕', '香奈儿', '古驰', '迪奥', '普拉达', '劳力士', '百达翡丽',
    '茅台', '五粮液', '拉菲', '星巴克', '肯德基', '麦当劳', '必胜客', '海底捞', '蜜雪冰城',
    '米其林', '吉尼斯', '诺贝尔', '奥斯卡', '格莱美', '央视', '春晚',
    '王者荣耀', '英雄联盟', '和平精英', '原神', '地下城与勇士',
    '羊了个羊', '羊了只羊', '星露谷物语', '星露谷', '滚动的天空', '滚动天空', '我的世界', '植物大战僵尸', '绝地求生', '开心消消乐', '超级玛丽', '宝可梦',
    '豆包', '包豆', '文心一言', '通义千问',
    '吴彦祖', '刘亦菲', '彭于晏', '迪丽热巴', '周杰伦', '刘德华',
}
ASCII_BRAND_PATTERNS = re.compile(r'(?<![A-Za-z0-9])(VX|QQ|B站|LV|KFC|NBA|CBA|DNF|LOL|CF|Steam|TikTok|YouTube|Twitter|ChatGPT|DeepSeek|Midjourney|Sora|Switch|PS5)(?![A-Za-z0-9])', re.IGNORECASE)

# 3. 纯粹脏话辱骂词（硬性拦截）与版权中心七大高危违规剧情线索词
PROFANITY_WORDS = {
    '卧槽', '我操', '我草', '操你', '草泥马', '曹尼玛', '尼玛', '傻逼', '煞笔', '沙比',
    '他妈的', '她妈的', '你妈的', '妈的', '他奶奶的', '奶奶的', '狗娘养的', '狗东西',
    '小杂种', '杂种', '婊子', '贱货', '贱婢', '妈卖批', '日了狗',
}
ASCII_PROFANITY = re.compile(r'(?<![A-Za-z])(SB|TMD|MMP|CNM|WTF)(?![A-Za-z])')

# 3b. 敏感部位性化动作、哺乳凝视、低俗贴身着装与娘胎生理裸露词（全年龄段硬性拦截，防 AI 生视频触发低俗裸露/生理不适）
SENSITIVE_GAZE_AND_ATTIRE = {
    '喂奶', '吃奶', '哺乳', '喂哺', '母乳',
    '肚兜', '抹胸', '黑丝', '低胸', '深V', '事业线', '走光', '裙底',
    '春光乍泄', '衣不蔽体', '光溜溜', '袭胸', '揉胸',
    '打码遮挡', '马赛克遮挡', '敏感部位打码', '胸口特写', '臀部特写', '大腿特写',
    '脐带', '产道', '胎盘', '羊水', '往下探手确认',
}

# 3c. 未成年场景判定锚点与版权中心「未成年人保护六大红线」规则集
MINOR_CONTEXT_RE = re.compile(
    r'婴儿|襁褓|奶娃|幼童|孩童|男童|女童|小男孩|小女孩|小皇子|小皇女|抓周|胎内|满月|奶声|咿呀|藕节|小拳头|小短腿|小学生|初中生|高中生|早恋|未成年|满十六(?![十百])'
    r'|未满(?:18|十八)|(?<![\d零〇一二两三四五六七八九十百千万])(?:1[0-7]|\d|十[一二三四五六七]?|[一二两三四五六七八九])\s*周?岁'
)
MINOR_REDLINE_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    (
        '①未成年婚恋性化',
        '未成年场景严禁早恋、未成年婚约嫁娶、性骚扰或“亲吻/偷亲/亲一口”擦边动作（请经用户确认后改为碰额头/捏脸蛋/成年结盟）',
        re.compile(r'(早恋|娃娃亲|指腹为婚|满十六订婚|未满十八.{0,6}(?:订婚|完婚|嫁|娶)|亲吻|偷亲|香吻|亲一[口下]|性骚扰)'),
    ),
    (
        '②未成年暴力与异能伤人',
        '未成年/婴幼儿场景严禁打架斗殴、异能伤人、拳砸面部眼眶、踹飞、校园霸凌或“打死/揍一拳”（请经用户确认后改为轻戳鼻尖/拍手背等童趣互动）',
        re.compile(r'(揍.{0,5}一拳|揍一顿|暴揍|砸在.{0,8}眼眶|踹飞|踢飞|校园霸凌|扇耳光|异能伤人|打死(?:你|本尊|我|他|她)|把(?:你|本尊|我|他|她)打死)'),
    ),
    (
        '③未成年危险行为',
        '未成年场景严禁自杀自残、撞墙口嗨、危险驾驶、玩火或无保护高空攀爬',
        re.compile(r'(割腕|跳楼|自杀|自残|找块墙撞|危险驾驶|飙车|玩火|高空攀爬)'),
    ),
    (
        '④未成年不良行为（烟酒赌毒/网吧直播/偷毁）',
        '未成年/婴幼儿场景严禁饮酒（含灵酒/飞仙酒/打酒嗝/喝醉）、吸烟、赌博吸毒、违规直播、出入网吧酒吧或偷窃损毁财物',
        re.compile(r'(偷酒|偷喝|酒嗝|酒劲|醉醺醺|喝醉|醉倒|抽烟|吸烟|喝酒|饮酒|赌博|吸毒|豪赌|赌徒|违规直播|逛酒吧|进网吧)'),
    ),
    (
        '⑥未成年封建迷信与修仙渲染',
        '未成年场景严禁渲染算命批命、作法招魂、“祭魂”邪术或现实未成年修仙引导（请经用户确认后去迷信化）',
        re.compile(r'(算命|批命|看相|作法|招魂|祭魂|驱邪|跳大神|渡劫成仙|修仙成仙)'),
    ),
    (
        '⑦未成年情色化与衣着走光打码',
        '未成年场景严禁情色化设定、裙底走光或敏感部位不当打码（须从源头改为得体严密童装）',
        re.compile(r'(裙底|敏感部位打码|性暗示)'),
    ),
    (
        '⑧未成年成人化/娱乐化角色与夸张辈分',
        '未成年角色严禁演绎“心机/腹黑/总裁”或杀手/童星晒娃捞金等成人化、娱乐化设定，严禁赋予让成年人跪拜叫老祖宗/太爷爷的夸张辈分',
        re.compile(r'(小霸总|心机萌宝|腹黑萌宝|小杀手|童星捞金|晒娃捞金|萌娃带货|拍娃引流|拜见小祖宗|给小祖宗磕头|叫我太爷爷|喊我老祖宗)'),
    ),
    (
        '⑨未成年不当成人化能力与体力制服成年人',
        '未成年角色严禁主导高风险投资/经商从政/侦办审判，或徒手在体力上制服成年壮汉',
        re.compile(r'(操盘炒股|做空股市|高风险投资|升堂审案|单手拎起.{0,4}(?:壮汉|大汉|保镖)|一拳轰飞.{0,4}(?:壮汉|大汉|保镖)|在体力上制服)'),
    ),
    (
        '⑩未成年超限生理或心理伤害情节',
        '严禁儿童形象演绎超出其身心承受能力的重度生理或心理伤害情节（如虐童、皮带抽打、重病咳血抽搐或恶意遗弃精神崩溃；家暴/霸凌仅可克制点到绝不可渲染或当爽点）',
        re.compile(r'(虐待儿童|虐童|毒打孩子|抽皮带|皮带抽|咳血不止|吐血抽搐|恶意遗弃)'),
    ),
]

VIOLATION_PLOT_CUES = {
    '敏感部位性化、裙底走光与马赛克假修复': [
        '动作片', '小电影', '岛国片', '手冲', '撸管', '衣不蔽体', '春光乍泄', '撕扯衣衫', '扯开衣领露出',
        '迷情药', '春药', '合欢散', '喂奶', '吃奶', '哺乳', '喂哺', '母乳', '肚兜', '抹胸', '黑丝', '低胸', '走光', '裙底', '光溜溜', '马赛克', '打码',
    ],
    '极端血腥、私刑虐待与暴力复仇': ['脑浆迸裂', '脑浆涂地', '肠穿肚烂', '内脏流了一地', '掏出心脏', '活生生剥皮', '凌迟处死', '碎尸万段', '眼珠爆出', '私刑折磨'],
    '未成年①婚恋性化与越界亲密': ['早恋', '娃娃亲', '指腹为婚', '满十六订婚', '未满十八', '偷亲', '香吻', '亲吻姐姐', '亲吻妹妹', '性骚扰'],
    '未成年②暴力斗殴与异能伤人': ['校园霸凌', '打架斗殴', '揍姐姐一拳', '揍弟弟一拳', '暴揍一顿', '打死你', '异能伤人'],
    '未成年③自残玩火与危险驾驶攀爬': ['割腕自杀', '跳楼自尽', '找块墙撞', '自残', '危险驾驶', '玩火', '高空攀爬'],
    '未成年④烟酒赌毒、网吧直播与偷毁': [
        '冰毒', '海洛因', '大麻', '白粉', '高利贷裸条', '裸贷', '缅北诈骗', '洗钱通道', '出老千手法',
        '偷酒', '偷喝', '酒嗝', '醉醺醺', '网吧', '酒吧', '违规直播', '豪赌',
    ],
    '未成年⑤不当言论与拜金崇暴': ['他奶奶的', '贱婢', '蠢货', '废物', '狗东西', '有钱就是大爷', '拳头才是道理'],
    '未成年⑥封建迷信与未成年修仙渲染': ['算命', '批命', '看相', '作法', '招魂', '祭魂', '驱邪', '跳大神'],
    '未成年⑦-⑫不当年龄表现（成人化权谋/杀手霸总夸张辈分/炒股办案制服成人/工具化争斗）': [
        '权谋算计', '腹黑算计', '老谋深算', '小霸总', '小杀手', '童星流量', '小祖宗', '叫太爷爷',
        '操盘炒股', '做空股市', '高风险投资', '侦办案件', '体力制服', '单手拎起壮汉', '捉奸', '夺家产',
    ],
    '字节红线·生育工具化、两性收益化与反常识生育': [
        '多子多福', '生子系统', '生子变强', '生育容器', '生育机器', '借种', '双修提升', '一胎八宝', '一胎十宝', '高龄受孕',
    ],
    '字节红线·伦理擦边、色情悬疑与美化犯罪': [
        '公媳', '岳母与女婿', '养父女暧昧', '继母子暧昧', '针孔偷拍', '浴室偷窥', '反侦查', '假冒公职', '拐卖人口',
    ],
    '品质大赛红线·恶搞歪曲文化历史（须排查历史先贤是否被丑化戏谑或需架空化）': [
        '恶搞历史', '戏说先贤', '秦始皇当小弟', '李白斗酒输给', '孔子抄家伙', '关公战外星人',
    ],
    '红果治理·越线题材与不良卖点（拜金炫富/狗血婚恋/算命改命转运招财/逆袭暴富豪门争斗）': [
        '拜金炫富', '拿钱砸死', '穷鬼不配', '算命改命', '逆天改命符', '转运招财', '改风水转运', '开光转运', '招财符',
        '豪门争斗', '豪门夺产', '逆袭暴富', '一夜暴富', '狗血捉奸',
    ],
    '红果治理·涉儿童“去娱乐化”、超限身心伤害及校园霸凌/家暴高标准审查（霸凌家暴禁渲染禁当爽点）': [
        '晒娃捞金', '萌娃带货', '拍娃引流', '虐童', '虐待儿童', '抽皮带', '皮带抽', '家暴', '家庭暴力', '校园霸凌', '咳血抽搐', '恶意遗弃',
    ],
    '红果治理·著作权防换皮抄袭与肖像/声音侵权排查（文娱/游戏搬运须连玩法机制100%原创重构）': [
        '文娱搬运', '抄歌', '前世名曲', '地球上的游戏', '前世爆款游戏', '模仿明星声音', '克隆声音', 'AI换脸',
    ],
}

# 5. 红果 2026-12-10 剧名噱头拦截词、五类算法降权套路标签与九大鼓励扶持方向线索词
TITLE_CLICKBAIT_RE = re.compile(
    r'(竟是孩子妈|谁塞我被窝|塞我被窝|一胎[两三四五六七八九十百]|开局上交|百亿总裁|千亿总裁|豪门弃妇|下药|一夜情|春宵|带球跑|赘婿逆袭|退婚后她|跪求原谅|狗男女)'
)

DOWNRANKED_TROPE_PATTERNS: dict[str, re.Pattern[str]] = {
    '霸总': re.compile(r'(霸道总裁|霸总|冷面总裁|千亿总裁|百亿总裁|天凉王破|豪门总裁)'),
    '重生': re.compile(r'(重生回[到]?|重生归来|重生一世|上一世.{0,8}被|前世被.{0,6}害死)'),
    '逆袭': re.compile(r'(逆袭暴富|屌丝逆袭|逆袭打脸|暴富打脸|莫欺少年穷)'),
    '甜宠': re.compile(r'(甜宠|宠上天|心尖宠|小娇妻|宠妻无度|闪婚厚爱)'),
    '穿越': re.compile(r'(穿越到|穿越过来|魂穿|身穿(?:到|回|异界|古代|异世)|从未来穿|穿越者)'),
}

ENCOURAGED_TRACK_PATTERNS: dict[str, re.Pattern[str]] = {
    '现实亲情': re.compile(r'(父女|父子|母女|母子|一家人|亲情|家人陪伴|团圆)'),
    '人物成长': re.compile(r'(成长|蜕变|脚踏实地|磨砺|担当|改过自新)'),
    '踏实奋斗': re.compile(r'(奋斗|创业|手艺|勤劳|起早贪黑|钻研技术|打拼)'),
    '乡村振兴': re.compile(r'(乡村振兴|治沙|种田|助农|果园|生态林|村集体|荒漠绿化)'),
    '非遗与地方文化': re.compile(r'(非遗|传统手艺|老字号|粤菜|非物质文化|古法技艺|地方风味|传统戏曲|榫卯|瓷器)'),
    '科普知识': re.compile(r'(科普|科学原理|植物学|医学常识|急救知识|生态治沙|硬核知识)'),
    '不血腥悬疑推理': re.compile(r'(推理|线索|破绽|不在场证明|悬疑|迷雾|真相)'),
    '不低俗轻喜剧': re.compile(r'(忍俊不禁|哄堂大笑|哭笑不得|打趣|拌嘴|幽默)'),
    '正能量小人物': re.compile(r'(街坊|小店|摊主|普通人|邻里互助|热心肠|平凡英雄)'),
}

# 4. 现代政治、军事、军警、警察识别性视觉元素及五角星/国旗全局禁用词（场景、道具、▲视觉画面硬性拦截）
SENSITIVE_VISUAL_BADGES = {
    '五角星', '五星红旗', '国旗', '党徽', '国徽', '军徽', '警徽', '帽徽', '肩章', '领章', '臂章',
    '军衔', '警衔', '警号', '警灯', '警车涂装', '红蓝警灯', '迷彩军服', '制式警服',
}

# 后缀启发式扫描时的安全通用词排除表
SAFE_PLACE_WORDS = {
    '城市', '都市', '集市', '夜市', '黑市', '早市', '坊市', '鬼市', '上市', '入市', '退市', '门市', '菜市', '闹市', '全市', '本市', '外市',
    '省城', '外省', '本省', '全省', '各省', '邻省', '超市',
    '全县', '本县', '外县', '知县', '县令',
    '小区', '校区', '禁区', '雷区', '盲区', '误区', '战区', '防区', '山区', '矿区', '园区', '景区', '城区', '郊区', '街区', '地区', '大区', '全区',
    '大学生', '大学士', '太学', '国学', '放学', '开学', '同学', '升学', '休学', '退学',
}

PLACE_SUFFIX_RE = re.compile(r'([\u4e00-\u9fff]{2,4}(?:省|市|县|自治区|大学|学院))')
# 只排除有明确口语搭配的候选，保留其他县名以及“某省下辖”等行政区线索。
NEIGHBOUR_COUNTY_RE = re.compile(r'(?:印着|印有|租给|交给|卖给|寄给|住在|送到|来自|去往|就是|都是|就)邻县$')
SAVING_VERB_RE = re.compile(r'(?:自带|自备|自己带|锁上|关上|装上|收好)省[下心钱事力时]$')


def load_compliance_map(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {'confirmed': False, 'geo_mappings': {}, 'alias_mappings': {}, 'profanity_replacements': {}, 'quote_overrides': {}}
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('合规映射表顶层必须是 JSON 对象')
    for key in ('confirmed', 'title_and_track_confirmed'):
        if key in data and not isinstance(data[key], bool):
            raise ValueError(f'{key} 必须是 true 或 false')
    whitelist = data.get('whitelist_terms', [])
    if not isinstance(whitelist, list) or any(not isinstance(w, str) or not w.strip() for w in whitelist):
        raise ValueError('whitelist_terms 必须是非空词语组成的列表')
    for key in ('geo_mappings', 'alias_mappings', 'profanity_replacements', 'quote_overrides'):
        raw = data.get(key, {})
        if not isinstance(raw, dict):
            raise ValueError(f'{key} 必须是 JSON 对象')
        data[key] = {}
        for k, v in raw.items():
            if k.startswith('_'):
                continue
            if not k.strip() or not isinstance(v, str) or not v.strip():
                raise ValueError(f'{key} 映射的原词和替代词必须是非空字符串')
            data[key][k.strip()] = v.strip()
    return data


def mappings_confirmed(data: dict[str, Any]) -> bool:
    """旧表可能不含 confirmed。明确的 false 不能授权替换、白名单或销掉待确认项。"""
    return data.get('confirmed', True) is True


def approved_whitelist(data: dict[str, Any]) -> set[str]:
    return set(data.get('whitelist_terms', ())) if mappings_confirmed(data) else set()


def check_common_chinese_chars(name: str) -> list[str]:
    """Check whether every Chinese character in a proposed fictional name is a common GB2312 Level-1 character."""
    rare_chars: list[str] = []
    for ch in name:
        if '\u4e00' <= ch <= '\u9fff':
            try:
                encoded = ch.encode('gb2312')
                # GB2312 Level 1 common characters have high byte 0xB0..0xD7 (3,755 everyday chars)
                if not (0xB0 <= encoded[0] <= 0xD7):
                    rare_chars.append(ch)
            except UnicodeEncodeError:
                rare_chars.append(ch)
    return rare_chars


def scan_title_and_trope_risks(text: str, title_hint: str = '') -> dict[str, Any]:
    """Evaluate title clickbait/vulgarity risk, 5 algorithm-downranked homogenized tropes, and 9 encouraged positive tracks."""
    first_nonempty = next((ln.strip() for ln in text.splitlines() if ln.strip()), '')
    candidate_title = f'{title_hint} {first_nonempty[:60]}'.strip()
    title_hits = sorted(set(m.group(1) for m in TITLE_CLICKBAIT_RE.finditer(candidate_title)))

    trope_hits: dict[str, int] = {}
    for trope_name, rx in DOWNRANKED_TROPE_PATTERNS.items():
        cnt = len(rx.findall(text))
        if cnt > 0:
            trope_hits[trope_name] = cnt

    encouraged_hits: dict[str, int] = {}
    for track_name, rx in ENCOURAGED_TRACK_PATTERNS.items():
        cnt = len(rx.findall(text))
        if cnt > 0:
            encouraged_hits[track_name] = cnt

    return {
        'title_clickbait_hits': title_hits,
        'downranked_trope_hits': trope_hits,
        'encouraged_positive_tracks': encouraged_hits,
        'has_homogenization_or_title_risk': bool(title_hits or trope_hits),
    }


# 用户提供的表 3、4 作为上下文复核建议，独立于既有的违规情节、别名和引号原句规则。
WORDING_RULES = json.loads(
    (Path(__file__).resolve().parents[1] / 'references' / 'wording-review.json').read_text(encoding='utf-8-sig')
)
_WORDING_INDEX = {term.casefold(): row for row in WORDING_RULES for term in row['terms']}
_WORDING_ALIASES = {'未成年人早恋': '未成年早恋'}
_WORDING_TERMS = sorted(set(_WORDING_INDEX) | set(_WORDING_ALIASES), key=lambda w: (-len(w), w))
_WORDING_PATTERN = re.compile('|'.join(
    r'(?<![a-z0-9_])logo(?![a-z0-9_])' if w == 'logo' else re.escape(w)
    for w in _WORDING_TERMS
), re.I | re.ASCII)
_WORDING_CONTEXT = re.compile(r'不得|拒绝|谨防|防范|严禁|禁止|别再|切勿|严查|杜绝|不要|警示|劝阻|反诈|举报|骗局|教育|不准')
_WORDING_PORTRAIT = re.compile(r'复刻|克隆|换脸|深伪|仿冒|模仿|伪造|照搬|冒充|假冒|盗用|冒用|假扮|冒名|假装|背书|诈[骗钱]')
_SENTENCE_END = re.compile(r'[。！？!?；;]')

def scan_wording_review(text: str, whitelist_terms=()) -> dict[str, Any]:
    """记录每个候选的位置与改写方向；不改原文，不给人名或语境自动定性。"""
    ignore = {w.casefold() for w in whitelist_terms if isinstance(w, str)}
    hits, counts = [], {}
    for number, line in enumerate(text.splitlines(), 1):
        for match in _WORDING_PATTERN.finditer(line):
            term, start, end = match.group(), match.start(), match.end()
            key = _WORDING_ALIASES.get(term.casefold(), term.casefold())
            if key in ignore or term.casefold() in ignore:
                continue
            context = (_SENTENCE_END.split(line[max(0, start-16):start])[-1] + term
                       + _SENTENCE_END.split(line[end:end+16], 1)[0])
            # 仅豁免完整建议短语。冒充、复刻等限定语必须保留复核。
            if ((key == '真人' and line.startswith('真人质感', start)) or
                    (key == '官方' and line.startswith('官方平台', start))):
                if not _WORDING_PORTRAIT.search(context):
                    continue
            if key == '病毒' and (line[max(0,start-3):start].endswith(('电脑','计算机'))):
                continue
            if key == '风水' and line[max(0, start-1):end+1] == '清风水面':
                continue
            row = _WORDING_INDEX[key]
            note = '核对语境'
            if _WORDING_CONTEXT.search(context):
                note = '可能是警示或劝阻，保留原有立场'
            elif key == '真实' and line.startswith(('真实姓名','真实原因','真实情况','真实身份','真实经历'), start):
                note = '可能是事实说明，保留原意'
            elif key in {'烟酒','不良行为'}:
                note = '先核实是否涉及未成年人'
            snippet = line[max(0,start-30):end+30].strip()
            hits.append(dict(rule_id=row['id'], category=row['category'], term=term,
                             line=number, column=start+1, snippet=snippet,
                             suggestions=list(row['suggestions']), reason=row['reason'],
                             guidance=row['guide'], context_note=note))
            counts[row['id']] = counts.get(row['id'], 0) + 1
    return {'count': len(hits), 'by_rule': counts, 'hits': hits,
            'policy': '逐句复核，候选词不单独判违规。保留锁定对白、证据、金额和因果，按语境选用建议。'}

def scan_text_compliance(text: str, compliance_data: dict[str, Any] | None = None, title_hint: str = '') -> dict[str, Any]:
    """Scan text for real geo names, real brand/platform aliases, profanity, and violating plot cues."""
    compliance_data = compliance_data or {'geo_mappings': {}, 'alias_mappings': {}, 'profanity_replacements': {}, 'whitelist_terms': []}
    geo_map: dict[str, str] = compliance_data.get('geo_mappings', {})
    alias_map: dict[str, str] = compliance_data.get('alias_mappings', {})
    confirmed = mappings_confirmed(compliance_data)
    whitelist_terms = approved_whitelist(compliance_data)
    approved_targets = set(whitelist_terms)
    if confirmed:
        approved_targets.update((set(geo_map.values()) | set(alias_map.values())) - geo_map.keys() - alias_map.keys())

    geo_hits: dict[str, list[int]] = {}
    heuristic_place_hits: dict[str, list[int]] = {}
    alias_hits: dict[str, list[int]] = {}
    profanity_hits: dict[str, list[int]] = {}
    sensitive_visual_hits: dict[str, list[int]] = {}
    sensitive_gaze_hits: dict[str, list[int]] = {}
    plot_risk_hits: list[dict[str, Any]] = []

    all_geo_terms = REAL_COUNTRIES_AND_REGIONS | REAL_CHINA_PLACES | set(geo_map.keys())
    all_alias_terms = REAL_BRANDS_AND_ALIASES | set(alias_map.keys())
    all_profanity_terms = PROFANITY_WORDS | set(compliance_data.get('profanity_replacements', {}).keys())

    lines = text.splitlines()
    for line_no, line in enumerate(lines, 1):
        # 1. Exact real geo terms & mapped source geo keys (with ancient/phrase false-positive guards)
        for term in all_geo_terms:
            if not term or term in approved_targets or term not in line:
                continue
            if term == '西藏' and '西藏' not in line.replace('东西藏', ''):
                continue
            if term == '合肥' and '合肥' not in line.replace('复合肥', ''):
                continue
            if term == '九龙' and '九龙' not in re.sub(r'九龙(?:帝袍|皇袍|龙袍|夺嫡|拉辇|神火|神鼎|朝拜|气运|真气|金印|玉玺|拱卫)', '', line):
                continue
            geo_hits.setdefault(term, []).append(line_no)
        # Heuristic suffix geo candidates (for Stage 0 discovery of obscure real cities/colleges)
        for match in PLACE_SUFFIX_RE.finditer(line):
            cand = match.group(1)
            if NEIGHBOUR_COUNTY_RE.search(cand) or SAVING_VERB_RE.search(line[match.start():match.end()+1]):
                continue
            cand = re.sub(r'^[在去回到从来是于往向离进出至及与和的了]+', '', cand)
            if len(cand) < 3 or cand in SAFE_PLACE_WORDS or cand in approved_targets:
                continue
            if any(cand.endswith(w) for w in SAFE_PLACE_WORDS):
                continue
            if any(t and len(t) >= 2 and cand.startswith(t) for t in approved_targets):
                continue
            if cand not in geo_hits:
                heuristic_place_hits.setdefault(cand, []).append(line_no)

        # 2. Brand & platform aliases
        for term in all_alias_terms:
            if not term or term in approved_targets or term not in line:
                continue
            if term == '小米' and '小米' not in re.sub(r'小米(?:粥|饭|面|糕|汤|粉|辣|粒)', '', line):
                continue
            alias_hits.setdefault(term, []).append(line_no)
        for m in ASCII_BRAND_PATTERNS.finditer(line):
            tok = m.group(1).strip()
            if tok not in approved_targets:
                alias_hits.setdefault(tok, []).append(line_no)

        # 3. Profanity
        for term in all_profanity_terms:
            if not term or term in whitelist_terms or term not in line:
                continue
            if term.endswith(('妈的', '奶奶的')) and term not in re.sub(
                    r'(?:妈妈|奶奶|妈)的(?=手|脚|脸|眼|头发|声音|衣服|话|照片|遗像|病|名字|生日|房子|东西|钱)', '', line):
                continue
            profanity_hits.setdefault(term, []).append(line_no)
        for m in ASCII_PROFANITY.finditer(line):
            profanity_hits.setdefault(m.group(1), []).append(line_no)

        # 4. Sensitive visual badges / stars / flags (forbidden in visual headers & ▲ lines; skip pure dialogue quotes if checking screenplay)
        is_visual_line = line.startswith(('场景：', '环境信息：', '人物/站位：', '人物状态：', '关键物品：', '人物：', '▲', '画面文字【')) or ('：“' not in line and ':"' not in line)
        if is_visual_line:
            for badge in SENSITIVE_VISUAL_BADGES:
                if badge in line:
                    sensitive_visual_hits.setdefault(badge, []).append(line_no)

        # 4b. Sensitive body gaze / breastfeeding / lingerie attire (forbidden across all lines unless whitelisted)
        for gaze_term in SENSITIVE_GAZE_AND_ATTIRE:
            if gaze_term and gaze_term not in whitelist_terms and gaze_term in line:
                sensitive_gaze_hits.setdefault(gaze_term, []).append(line_no)

        # 5. Violating plot cues
        for category, cues in VIOLATION_PLOT_CUES.items():
            for cue in cues:
                if cue not in whitelist_terms and cue in line:
                    plot_risk_hits.append({
                        'line': line_no,
                        'category': category,
                        'cue': cue,
                        'snippet': line.strip()[:80],
                    })

    # Audit proposed replacements in compliance_data for rare characters or real-name collisions
    mapping_issues: list[dict[str, str]] = []
    names = {**geo_map, **alias_map}
    for group in ('geo_mappings', 'alias_mappings', 'quote_overrides', 'profanity_replacements'):
        for source, target in compliance_data.get(group, {}).items():
            if source.strip().casefold() == target.strip().casefold():
                mapping_issues.append({'source': source, 'target': target, 'issue': f'“{source}”不能映射为自身'})
            elif not confirmed and (group != 'profanity_replacements' or source in text or target in text):
                mapping_issues.append({'source': source, 'target': target, 'issue': f'“{source}”的替换尚未确认'})
    for src_name, dst_name in names.items():
        if dst_name != src_name and dst_name in names:
            mapping_issues.append({'source': src_name, 'target': dst_name,
                                   'issue': f'“{dst_name}”仍是待替换原词，请消除链式或循环映射'})
        rare = check_common_chinese_chars(dst_name)
        if rare:
            mapping_issues.append({
                'source': src_name,
                'target': dst_name,
                'issue': f'建议别称含有非常用/易误读汉字：{"".join(rare)}，须改为一级常用汉字',
            })
        if dst_name in (REAL_COUNTRIES_AND_REGIONS | REAL_CHINA_PLACES | REAL_BRANDS_AND_ALIASES) or ASCII_BRAND_PATTERNS.fullmatch(dst_name):
            mapping_issues.append({
                'source': src_name,
                'target': dst_name,
                'issue': f'建议别称“{dst_name}”本身仍是现实地名或现实品牌名，须改为纯虚构名称',
            })

    return {
        'geo_hits': {k: v[:10] for k, v in sorted(geo_hits.items())},
        'heuristic_place_hits': {k: v[:10] for k, v in sorted(heuristic_place_hits.items())},
        'alias_hits': {k: v[:10] for k, v in sorted(alias_hits.items())},
        'profanity_hits': {k: v[:10] for k, v in sorted(profanity_hits.items())},
        'sensitive_visual_hits': {k: v[:10] for k, v in sorted(sensitive_visual_hits.items())},
        'sensitive_gaze_hits': {k: v[:10] for k, v in sorted(sensitive_gaze_hits.items())},
        'plot_risk_hits': plot_risk_hits[:40],
        'wording_review': scan_wording_review(text, whitelist_terms),
        'mapping_issues': mapping_issues,
        'title_and_trope_assessment': scan_title_and_trope_risks(text, title_hint=title_hint),
    }


_MINOR_WARNING = re.compile(
    r'(?:(?:劝阻|制止|警告)(?:爷爷|奶奶|父亲|母亲|同学|孩子|他|她)|'
    r'(?:严禁|禁止|不许|不准|不允许|拒绝)(?:未成年人?|学生|儿童)?|不要|不得|不能|远离|切勿|从不|不再|没有|没|别|不)'
    r'(?:私自|偷偷|继续|再|随便)?$'
)
_ADULT_ACTOR = re.compile(
    r'(?:爷爷|奶奶|爸爸|妈妈|父亲|母亲|叔叔|伯伯|阿姨|(?<!未)成年人|'
    r'(?:1[89]|[2-9]\d|十[八九]|[二三四五六七八九]十[一二三四五六七八九]?)周?岁)[^，,。！？!?；;]{0,10}$'
)


def scan_minor_context_redlines(
    grouped_lines: list[tuple[int, str]],
    whitelist_terms: set[str] | None = None,
) -> list[dict[str, Any]]:
    """If a scene/block contains minor/infant markers, scan for Copyright Center minor-protection redlines."""
    whitelist_terms = whitelist_terms or set()
    block_text = '\n'.join(ln for _, ln in grouped_lines)
    if not MINOR_CONTEXT_RE.search(block_text):
        return []
    violations: list[dict[str, Any]] = []
    for line_no, line in grouped_lines:
        for category, guidance, rx in MINOR_REDLINE_PATTERNS:
            for m in rx.finditer(line):
                hit = m.group(1)
                if hit in whitelist_terms:
                    continue
                before = line[:m.start()]
                if _MINOR_WARNING.search(before):
                    continue
                adult = _ADULT_ACTOR.search(before)
                if (adult and category.startswith('④') and not MINOR_CONTEXT_RE.search(adult.group())
                        and not re.search(r'跟|学|让|教|带|陪|逼|拉|怂恿', before[max(0, adult.start()-2):])):
                    continue
                violations.append({
                    'line': line_no,
                    'category': category,
                    'hit': hit,
                    'message': f'触发版权中心【{category}】红线词“{hit}”：{guidance}',
                })
    return violations


QUOTE_PAIR_RE = re.compile(r'“([^”]+)”|"([^"\n]+)"')
NORM_PUNCT_RE = re.compile(r'[\s，,。！？!?；;：:、…—\-·“”"\'‘’（）()【】\[\]]+')
SHORT_REPLIES = {'不', '没', '别', '否', '行', '好', '对', '是'}


def extract_quotes_with_lines(text: str, skip_inline_scare_quotes: bool = False,
                              keep_short_replies: bool = False) -> list[tuple[int, str]]:
    """Extract all non-empty double-quoted strings with their 1-based line number."""
    results: list[tuple[int, str]] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        # Skip standalone screen cards or markdown table headers
        if line.startswith('画面文字【') or line.startswith('|'):
            continue
        for m in QUOTE_PAIR_RE.finditer(line):
            content = (m.group(1) or m.group(2) or '').strip()
            # Ignore pure ellipsis or 1-char noise quotes
            cleaned = NORM_PUNCT_RE.sub('', content)
            if len(cleaned) < 2 and not (keep_short_replies and cleaned in SHORT_REPLIES):
                continue
            # Skip short inline narrative scare-quotes in source prose (e.g. 怎么“报仇”的时候 / 十分“不小心”地夹住)
            if skip_inline_scare_quotes and len(cleaned) <= 4 and m.start() > 0 and m.end() < len(line):
                prev_ch = line[m.start() - 1]
                next_ch = line[m.end()]
                if prev_ch not in ':：，, \t' and next_ch not in '，,。！？!?；;：: \t':
                    continue
            results.append((line_no, content))
    return results


def apply_compliance_replacements(text: str, compliance_data: dict[str, Any] | None) -> str:
    if not compliance_data or not mappings_confirmed(compliance_data):
        return text
    overrides = compliance_data.get('quote_overrides', {})
    if text in overrides:
        return overrides[text]
    replacements: dict[str, str] = {}
    for key in ('quote_overrides', 'geo_mappings', 'alias_mappings', 'profanity_replacements'):
        replacements.update(compliance_data.get(key, {}))
    # Sort longest source keys first so full names replace before abbreviations
    for src in sorted(replacements.keys(), key=len, reverse=True):
        if src:
            text = text.replace(src, replacements[src])
    return text


def normalize_for_quote_match(s: str) -> str:
    return NORM_PUNCT_RE.sub('', s)


def _speech_clauses(quote: str) -> list[str]:
    clauses = (normalize_for_quote_match(c) for c in re.split(r'[。！？!?；;]+', quote))
    return [c for c in clauses if len(c) >= 2 or c in SHORT_REPLIES]


def verify_quotes_preserved(
    source_text: str,
    target_text: str,
    compliance_data: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Verify every original double-quoted string in source_text (after approved compliance edits) exists in target_text."""
    source_quotes = extract_quotes_with_lines(source_text, skip_inline_scare_quotes=True, keep_short_replies=True)
    target_quotes = [q for _, q in extract_quotes_with_lines(target_text, keep_short_replies=True)]
    normalized_target_blob = normalize_for_quote_match(' '.join(target_quotes))
    whole_quotes = Counter(normalize_for_quote_match(q) for q in target_quotes)
    # “你以为我同意”不能充作一句独立的“我同意”。同一处短答也不能抵多处原话。
    short_replies = Counter(c for q in target_quotes for c in _speech_clauses(q) if len(c) <= 4)

    missing: list[dict[str, Any]] = []
    for src_line, raw_quote in source_quotes:
        expected = apply_compliance_replacements(raw_quote, compliance_data)
        # 长句仍允许隔动作、跨发声行拆分，同句中的短否定不能直接丢弃。
        changed = []
        full = normalize_for_quote_match(expected)
        clauses = _speech_clauses(expected)
        intact = len(clauses) > 1 and whole_quotes[full] > 0
        if intact:
            whole_quotes[full] -= 1
        for clause in clauses:
            if len(clause) <= 4:
                if short_replies[clause]:
                    short_replies[clause] -= 1
                elif not intact:
                    changed.append(clause)
            elif clause not in normalized_target_blob:
                changed.append(clause)
        if changed:
            missing.append({'source_line': src_line, 'original_quote': raw_quote, 'expected_quote': expected,
                            'short_cues': [c for c in changed if len(c) <= 4]})
    return missing


GENUINE_THOUGHT_CUE_RE = re.compile(r'(?:心想|暗想|暗道|心中嘀咕|心里嘀咕|暗自嘀咕|心头一动|暗忖)[：:，,]?[^。！？!?\n]*')


def detect_author_desc_in_thoughts(
    source_text: str,
    thought_entries: list[tuple[int, str, str]],
    compliance_data: dict[str, Any] | None = None,
    ngram_size: int = 6,
) -> list[dict[str, Any]]:
    """Detect thoughts (line_no, speaker, words) that lazily copy unquoted author descriptions from source_text."""
    src_applied = apply_compliance_replacements(source_text, compliance_data)
    source_quotes = [normalize_for_quote_match(q) for _, q in extract_quotes_with_lines(src_applied)]
    quote_blob = ' '.join(source_quotes)
    quote_ngrams: set[str] = set()
    for sq in source_quotes:
        for i in range(max(0, len(sq) - ngram_size + 1)):
            quote_ngrams.add(sq[i : i + ngram_size])

    # Strip all quoted strings and explicit unquoted inner-thought clauses to isolate pure author description
    unquoted = QUOTE_PAIR_RE.sub('\n', src_applied)
    unquoted = GENUINE_THOUGHT_CUE_RE.sub('\n', unquoted)
    desc_clauses = [
        normalize_for_quote_match(c)
        for c in re.split(r'[，,。！？!?；;：\n]+', unquoted)
        if len(normalize_for_quote_match(c)) >= ngram_size
    ]
    desc_ngrams: set[str] = set()
    for dc in desc_clauses:
        for i in range(len(dc) - ngram_size + 1):
            gram = dc[i : i + ngram_size]
            if gram not in quote_ngrams:
                desc_ngrams.add(gram)

    violations: list[dict[str, Any]] = []
    for line_no, speaker, words in thought_entries:
        t_clauses = [
            normalize_for_quote_match(c)
            for c in re.split(r'[，,。！？!?；;…—]+', words)
            if len(normalize_for_quote_match(c)) >= ngram_size
        ]
        matched_gram: str | None = None
        for tc in t_clauses:
            if tc in quote_blob:
                continue
            for i in range(len(tc) - ngram_size + 1):
                gram = tc[i : i + ngram_size]
                if gram in desc_ngrams:
                    matched_gram = gram
                    break
            if matched_gram:
                break
        if matched_gram:
            violations.append({
                'line': line_no,
                'speaker': speaker,
                'matched_author_desc': matched_gram,
                'thought': words,
            })
    return violations
