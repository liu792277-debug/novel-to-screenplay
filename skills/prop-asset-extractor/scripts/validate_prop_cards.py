"""只复核，不删除。实体和出现形式分开，人工去向表可选。"""
from __future__ import annotations
import argparse
import unicodedata
import json
import re
from pathlib import Path
from collections import defaultdict

# 只核对视觉正文中的风格指令，保留物件上的引文、声线及具体形制。
STYLE_HINT = re.compile(
    r'画风|遵循前置提示词|风格待定|风格由用户|风格后期|超写实|电影级光影|渲染(?:风格|引擎)|(?:UE\s*5|虚幻引擎|PBR|Octane|Blender)(?![a-z])|'
    r'(?:2D|3D|三维|二维)\s*(?:动漫|动画|卡通|渲染|建模|CG|风格)|'
    r'写实(?:动物|人物|风|质感|主义)|真人质感|(?:国漫|日漫|韩漫|动漫|卡通|二次元|油画|水墨|水彩|素描|电影级|像素|插画|摄影|3D|2D|Q版|CG|手绘|漫画|古风插画)(?:风|效果|质感)|'
    r'(?:^|[，,。；、\s])(?:写实|二次元|国漫|动漫|卡通|3D|2D|CG|超写实|8K|4K)(?=[，,。；、\s]|$)', re.I)


def contains_style_hint(visual):
    return STYLE_HINT.search(re.sub(r'“[^”]*”|《[^》]*》|「[^」]*」', '', visual))


MEDIA=r'照片|相片|相纸|近照|旧照|截图|截帧|翻拍件|翻拍照|复印件|复印页|扫描件|扫描图|投影图|投影片|投影|相册图|局部图|特写|视频画面|监控截图|录像截图|手机截图|手机照片|翻拍照片|复印本|扫描版|复制件|副本|冲印照片|复印稿|放大图|局部特写|拍照图|照片打印件|打印件'
SIDES=r'正面|背面|侧面|反面|正视图|侧视图|俯视图|完好|损坏|破损|打开|关闭|开启|上锁|落锁|解锁|合上|锁住|开启后|原貌|收起|展开|折叠|干燥|湿透|沾水|空白|签字后|签字前|签名版|缺口|平整|划痕|洇墨|污损|签印|磨损|撕裂|开盖|合盖'
VARIANT=re.compile(r'(?:[（(][^（）()]*?(?:'+MEDIA+'|'+SIDES+r')[^（）()]*?[）)]|的?(?:'+MEDIA+r'|正面|背面|侧面|正视图|反面|俯视图))$')
VIEWS=re.compile(r'(?:'+MEDIA+r'|聊天页|回放页|录音页|转账页|界面|预览页|成功页|提醒页|计算器页|到账页)(?:[（(].*?[）)])?$')
EVERYDAY=re.compile(r'(?:铅笔|圆珠笔|签字笔|筷子|搪瓷杯|水杯|碗|水瓶|瓶装水|矿泉水|报纸|毛巾|托盘|塑料袋|食盐|青菜|花生米|充电线|纸巾|普通手机)$')
PHOTO=re.compile('全家福|遗像|结婚照|合影|毕业照|证件照|照片墙|相框|相片夹|相册')
def compact(s):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',s)).casefold()
def base_of(name):
    key=compact(name)
    key=re.sub(r'^(?:手机拍摄的|屏幕中的|照片中的|照片里拍到的)','',key)
    for _ in range(5):
        shorter=VARIANT.sub('',key)
        if shorter==key:
            shorter=re.sub(r'(?:的)?(?:原件|原物|实物|本体|原版|原件正本|打开后|损坏后|关闭后|开锁后|未签字版|已签字版)$','',key)
        if not shorter or shorter==key:break
        key=shorter
    return key

def check_shots(plan, names, tokens, strict, err):
    """镜号来自分镜表。scene_image 是人工逐图确认的结果，不从物品或场景文字推测。"""
    groups=defaultdict(list)
    recurring=set()
    if not isinstance(plan,list):
        if strict:err('shot_plan','','核验分镜需要提供去向表。')
        return recurring
    for row in plan:
        if not isinstance(row,dict) or not isinstance(row.get('source'),str):
            continue
        source=row['source']
        target=row.get('target')
        action=row.get('action')
        identity=row.get('identity')
        ids=row.get('shot_ids')
        image=row.get('scene_image')
        if not strict and 'shot_ids' not in row and 'scene_image' not in row:
            continue
        if 'scene_image' in row:
            if not isinstance(image,str) or not image.strip() or action!='场景' or target!=image:
                err('scene_covered',source,'已在场景图内的物品只能引用该场景，不能另建道具卡。')
        elif action=='场景':
            err('scene_unverified',source,'请实际查图，确认后填写 scene_image 场景卡名，不能只凭场景文字排除。')
        if not isinstance(identity,str) or not identity.strip():
            err('shot_identity',source,'分镜记录缺少统一的实物标识 identity。')
            continue
        if not isinstance(ids,list) or not all(isinstance(v,str) and v.strip() for v in ids):
            err('shot_ids',source,'shot_ids 应为全剧唯一的分镜号字符串数组，不能使用次数或场次代替。')
            continue
        if not ids and action in ('独立','随场','随人'):
            err('shot_empty',source,'实物出镜需要至少一个有效分镜号。纯衍生画面请复用既有资产或后期处理。')
        groups[compact(identity)].append((source,action,target,set(map(compact,ids)),image))
    for group in groups.values():
        shots=set().union(*(row[3] for row in group))
        targets={row[2] for row in group if row[1] in ('独立','复用') and isinstance(row[2],str)}
        covered=any(row[4] for row in group)
        if covered:
            if targets or any(compact(row[0]) in tokens for row in group):
                err('scene_duplicate',group[0][0],'同一物品已经在场景图内，禁止按别名或其他镜号重复建立道具卡。')
            continue
        if len(targets)>1:
            err('shot_multi_target',group[0][0],'同一物品的各个镜号须指向同一张道具卡。')
        if len(shots)<2:
            continue
        if not targets.intersection(names):
            err('recurring_missing',group[0][0],f'同一道具在 {len(shots)} 个不同分镜中出镜，应建一张独立卡或复用已有卡。')
        for source,action,target,ids,image in group:
            if ids and action not in ('独立','复用'):
                err('recurring_route',source,'达到两个不同分镜，实物出镜记录不能仅随场、随人或后期处理。')
        recurring.update(targets)
    return recurring

def validate_props(cards, plan=None, scenes=None, original=None, require_shots=False):
    errors=[]; warnings=[]
    def report(where,code,name,detail):
        where.append(dict(code=code,name=name,message=detail))
    def err(code,name,detail):report(errors,code,name,detail)
    def warn(code,name,detail):report(warnings,code,name,detail)
    if not isinstance(cards,list):
        return dict(ok=False,errors=[dict(code='format',message='道具须为数组')],warnings=[])
    tokens={}; stems=defaultdict(list); names=set(); desc={}
    for i,c in enumerate(cards,1):
        if not isinstance(c,dict) or list(c)!=['name','aliases','description'] or not all(isinstance(v,str) for v in c.values()):
            err('fields',str(i),'必须按顺序填写 name、aliases、description 三个字符串字段。'); continue
        name,alias,dsc=c['name'],c['aliases'],c['description']
        if not name.strip() or name!=name.strip() or not dsc.strip() or re.search('[，、;；]',alias) or re.search('[,，]',name):
            err('invalid_card',name,'名称、描述或别名分隔符无效。');continue
        if contains_style_hint(dsc):
            err('image_style', name, '请去掉生图风格或渲染指令，保留物品形状、颜色、材质和必要文字。')
        names.add(name)
        for word in [name]+(alias.split(',') if alias else []):
            key=compact(word)
            if word!=name and (len(key)==1 or key in {'这个','那个','那东西','手机','杯子','瓶子','盒子','箱子','文件','钥匙','玉佩','丹药','丹瓶','信件'}):
                err('generic_alias',name,'别名须唯一指向该物品，请移除泛称：'+word)
            if not key or key in tokens:
                err('duplicate_name',name,'空称呼或与已有卡重名或别名冲突：'+word)
            else:tokens[key]=name
        key=compact(dsc)
        if key in desc:err('duplicate_description',name,'描述与“'+desc[key]+'”完全一致，请核实同物或补足区分依据。')
        desc[key]=name
        stem=base_of(name)
        stems[stem].append(name)
        if re.search(r'与|以及|旁配|组合装|[、+＋/／]',name) or re.search(r'旁配|左侧为.{1,30}右侧为|两件物品组合',dsc):
            warn('possible_bundle',name,'核实是否拼入不同物品。每件分别判断，不能合成一张。')
        if (VIEWS.search(name) and not PHOTO.search(name)) or re.search(r'(?:\(|（)(?:完好|破损|三道划痕|打开|关闭|背面|正面|原貌|平整)(?:\)|）)$',name):
            warn('derived_view',name,'先找实物、场景或终端。照片、复本、录屏或页面通常只记在分镜和叠字表。')
        if EVERYDAY.search(name):
            warn('incidental',name,'核查独立出图的必要性。仅作日常使用或背景装饰时随场呈现。')
    for root,group in stems.items():
        full=list(dict.fromkeys(group+([tokens[root]] if root in tokens else [])))
        if len(full)>1:
            err('same_base',full[0],'同一本体的影像、视角或状态重复，核对后只保留本体。涉及 '+'、'.join(full))
    if plan is None and (scenes is not None or original is not None):
        err('missing_plan','','核对原始清单或场景去向时须同时提供 --plan。')
    if plan is not None:
        if not isinstance(plan,list):
            err('plan_format','','去向表应为数组。')
        else:
            seen=set(); covered=set(); ids=defaultdict(set)
            canon={compact(n) for n in names}
            scene_names=set()
            if scenes is not None:
                if not isinstance(scenes,list) or not all(isinstance(s,dict) and isinstance(s.get('name'),str) for s in scenes):
                    err('scene_format','','场景表格式不对。')
                else:scene_names={s['name'] for s in scenes}
            for row in plan:
                if not isinstance(row,dict) or not all(isinstance(row.get(k),str) and row[k].strip() for k in ('source','action','reason')):
                    err('plan_entry','','每项需要来源名、去向分类与理由。'); continue
                n=row['source']; action=row['action']; target=row.get('target','')
                if not isinstance(target,str) or not target.strip() or not isinstance(row.get('note',''),str):
                    err('plan_target',n,'每项必须指明承接目标或方式，备注应为文本。')
                if compact(n) in seen:err('plan_repeat',n,'来源名称重复。请先合并关联场次。')
                seen.add(compact(n))
                if action not in ('独立','复用','随场','随人','后期','场景'):
                    err('plan_action',n,'未知去向分类。');continue
                if action=='独立':
                    if not isinstance(row.get('identity'),str) or not row['identity'].strip():
                        err('identity',n,'独立卡缺少全剧本体标识。')
                    elif isinstance(target,str):ids[compact(row['identity'])].add(target)
                    if not isinstance(target,str) or target not in names:err('missing_base',n,'独立卡目标不存在。')
                    elif target in covered:err('duplicate_target',n,'多个独立条目指向同一卡，其他项请登记为复用。')
                    else:covered.add(target)
                else:
                    if compact(n) in canon:err('should_reuse',n,'已明确随场、后期或复用，不能同时独立建卡。')
                    if action=='复用' and (not isinstance(target,str) or target not in names):err('missing_base',n,'复用目标未直接指向现有道具卡。')
                    if action=='场景' and (not isinstance(target,str) or not target or (scenes is not None and target not in scene_names)):err('missing_scene',n,'场景引用未找到。')
            if original is not None:
                if not isinstance(original,list) or not all(isinstance(c,dict) and isinstance(c.get("name"),str) and c["name"].strip() for c in original):
                    err("source_format","","原始清单须为带 name 的对象数组。")
                else:
                    sources={compact(c["name"]):c["name"] for c in original}
                    if len(sources)!=len(original):
                        err("source_duplicate","","原始清单存在重名。先区分同名异物，或将同物的关联场次汇到一起。")
                    for key in sorted(set(sources)-seen):
                        err("missing_disposition",sources[key],"原始候选缺少去向。")
                    for key in sorted(seen-set(sources)):
                        err("unknown_source",key,"去向表中的候选不在原始清单。")
            for item,targets in ids.items():
                if len(targets)>1:err('identity_conflict',item,'同一本体出现多张卡。')
            for n in sorted(names-covered):err('no_plan',n,'缺少独立建卡的依据。')
    recurring=check_shots(plan,names,tokens,require_shots,err)
    warnings=[w for w in warnings if not (w['code']=='incidental' and w['name'] in recurring)]
    return dict(ok=not errors,card_count=len(cards),errors=errors,warnings=warnings,
                scope='核对卡片、去向及已登记的分镜。实际出镜与场景图内已有物品由人工看图确认。')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('props',type=Path)
    p.add_argument('--plan',type=Path,help='内部道具去向表')
    p.add_argument('--scenes',type=Path,help='可选的场景 JSON')
    p.add_argument('--original',type=Path,help='可选的原始道具清单，逐项核对有无遗漏')
    p.add_argument('--require-shots',action='store_true',help='分镜齐备时要求逐项提供镜号、同物标识与场景图核对结果')
    a=p.parse_args()
    def load(f):
        if f is None:return None
        data=json.loads(f.read_text(encoding='utf-8-sig'))
        if data is None:raise ValueError('文件为空值')
        return data
    try:
        r=validate_props(load(a.props),load(a.plan),load(a.scenes),load(a.original),require_shots=a.require_shots)
    except (OSError,ValueError) as exc:r={'ok':False,'errors':[dict(code='input',message=str(exc))],'warnings':[]}
    print(json.dumps(r,ensure_ascii=False,indent=2))
    return 0 if r['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
