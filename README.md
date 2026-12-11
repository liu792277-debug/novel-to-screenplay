# 长篇小说转 AI 漫剧剧本工作台（V72 终极整合版）

本项目深度整合了以下四套核心体系的全部精华，并补齐了自动化合规扫描、双阶段防缩水校验与角色/差异化群像/纯场景资产提取工程能力：
1. **《原文精修 V7》**：消除作者上帝视角四手术、打斗招式七步全链路具象扩写、日常细节与断层对白主动补全、概括性表述零容忍、间接引语 100% 还原、四步详细闪回展开与多章 `_::~CHAPTER::~_` 分隔；
2. **《转剧本 V43》**：内心独白双轨严控、场外多生活场景轮换真人看屏口播弹幕、全角色服装款式颜色与单人长相体形剧本禁写保护；
3. **《长篇小说转剧本 V72 两行全能表头 + V69 双 RECORD 转场》**：精炼为 `场景：【内/外 全局唯一标准场景名｜季节（春/夏/秋/冬）｜时段｜天气或光线】` + `人物：【第0秒定格站位朝向 + 客观状态合一】` 两行表头（去除冗余物品行与“人物状态：无”，全局锁死标准场景名与连续季节，单条按 20—30 秒五类自然切点主动切分）、双 `_::~RECORD::~_` 独立画面文字转场、双栏情境化表情语气与跨批次锁定连续记录；
4. **《种梦漫剧 ZMMJ V1.6》核心精华**：每段 `▲` 灵魂三问、原文冗长作者解释脱水提核三刀法、`▲` 八大隐蔽非视觉私货清剿、信息弹出零延迟紧跟反应、风险提示必演拍板决策、180度空间轴线与持握/破坏物理状态连续性，以及全剧固定基础音色词 + 纯环境零人物场景资产提取。

---

## 一、 严格分步标准作业流（SOP）

1. **第 0 关：前置剧名/题材去套路风向评估、现实别名、防侵权与违规内容扫描（硬阻断确认）**
   - **红果 2026-12 治理新规与算法风向评估**：专项拦截低俗/伦理擦边/噱头剧名并给正向备选剧名；预警 `霸总 / 重生 / 逆袭 / 甜宠 / 穿越` 五类算法降权同质化套路，引导剥离套路标签转向 **亲情、成长、奋斗、乡村振兴、非遗与地方文化、科普知识、不血腥悬疑推理、不低俗轻喜剧、正能量小人物** 九大扶持方向（立住真实情感、人物成长与结尾正向落点）；
   - **越线题材、高标准未成年保护与三大防侵权扫描**：严禁 `拜金炫富、狗血婚恋、擦边诱导、渲染暴力、封建糟粕（算命改命、转运招财）`，禁用 `“逆袭暴富”“豪门争斗”` 卖点；涉儿童严守“去成人化/去工具化/去娱乐化”与禁超限身心伤害（校园霸凌、家庭暴力只可克制点到，严禁渲染或当爽点）；自动扫描现实地名、商业品牌/软件平台别名，并强制拦截文娱/游戏“只改名换皮抄袭”（须连核心玩法/设定100%原创重构）；
   - 生成**剧名/赛道定调表**、**一级常用汉字虚构别称表**与**无损戏剧张力合规改写表**，用户确认后存入 `01_合规与现实别名映射表.json`。
2. **第 1 关：阶段一 · 原文戏剧化精修（独立输出精修小说正文）**
   - 独立输出消除上帝视角、还原直接对白、展开详细闪回、演活悬浮多动作多表情 `系统精灵` 的精修小说稿，运行 `validate_stage1.py` 校验原台词 100% 保真与各章防缩水后，停下供用户确认锁定。
3. **第 2 关：阶段二 · V72 漫剧剧本转化 + 资产建档 + Python 全维质检**
   - 基于已锁定的精修稿输出 **V72 两行全能表头（含四格场景+季节锁死）** + **20—30 秒自然气口主动切分** + **V69 双 RECORD 转场剧本**；
   - **有对白必单独建档**：凡有任何一句发声的人物（含单句路人、场外看手机念弹幕网友、群聊发声者）100% 赋予唯一独立标准名单独建档，严禁使用 `群体·成员1` 或裸泛称发声；
   - **无对白纯背景群像千人千面**：零台词背景群像强制绑定脸型（≥4种）、五官骨相、年龄梯度、高矮胖瘦与发型轮廓高差异化反克隆规范；同步提取不含任何人物的纯环境场景清单；
   - 运行 `validate_screenplay.py` 与 `extract_assets.py`，未达 `ok: true`（0 errors）严禁交付。

---

## 二、 目录结构说明

- `AGENTS.md`：本工作区全局强约束守则（将本目录设为当前工作区后自动生效）
- `plugin/`：完整插件源码（已同步部署至 Antigravity 本地插件目录，并打包至 `dist/`）
  - `skills/novel-workflow-router/`：总控分步路由与前置合规扫描技能
  - `skills/stage1-novel-refinement/`：第一阶段网文戏剧化精修技能
  - `skills/stage2-screenplay-v72/`：第二阶段漫剧剧本主技能、跨章承接债务与系统十二功能补遗库、资产/连续性参考规范与全部 Python 脚本
  - `skills/character-sheet-extractor/`：【资产子路由 C1】角色与千人千面群像纯视觉设定图 JSON 提取技能（零文字零乱码、零明星肖像参考与零真人声线克隆侵权）
  - `skills/scene-asset-extractor/`：【资产子路由 C2】场景背景提取与拆分 JSON 提取技能（无敏感标识、无五角星、零人物）
  - `skills/prop-asset-extractor/`：【资产子路由 C3】重要物品与道具去商标保形 JSON 提取技能（无现实 Logo、无敏感标识、纯静态外观）
  - `skills/yinghua-project-cleaner/`：【工程后处理子路由 D】映画纪年工程参考图 `@图1..@图N` 顺序重排去重、多余挤占卡片剔除与 `画面文字【……】` 转场分镜一键清空技能
  - `skills/v67-screen-transition/`：双 RECORD 独立画面文字与详细闪回转场规范
- `standalone-prompts/`：五份独立 Markdown 提示词文件（前置扫描、阶段一精修、阶段二转剧本、角色提取、场景提取、重要物品提取）
- `project-template/`：每开一本新小说时直接复制使用的标准项目文件夹模板
- `dist/长篇小说转剧本_V72_终极整合完整包.zip`：兼容导入 Codex / GPT / 其他 Agent 平台的标准跨平台插件包

---

## 三、 配套 Python 命令行工具速查

```powershell
# 1. Stage 0 前置现实地名、现实别名、违规词与原文台词基线扫描
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\scan_compliance.py <原文.txt> --compliance <映射表.json>

# 2. Stage 1 精修小说稿质检（查原台词保真、各章防缩水比例、禁词残留、机械音与静音弹幕墙）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\validate_stage1.py <精修稿.txt> --source <原文.txt> --compliance <映射表.json>

# 3. Stage 2 剧本全维硬核质检（查两行含季节表头、全局场景名一致性、双RECORD转场、有对白必独立人物、严禁作者描述词转心声、双栏语气防偷懒、心声前置▲、原台词防漏改）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\validate_screenplay.py <剧本正式稿.txt> --source <精修稿.txt> --compliance <映射表.json>

# 4. 同地过长 RECORD 自然气口智能切分工具（可选，自动刷新两行表头并剔除远端无关人物）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\smart_split_records.py <剧本正式稿.txt> --output <切分后剧本.txt>

# 5. 自动提取/核验《单人角色 + 高差异化背景群像 + 全局标准场景资产建档表》与跨批末尾快照
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\extract_assets.py <剧本正式稿.txt> --title "项目名" --output <资产表.md> --json-export <资产包.json>

# 6. 映画纪年工程参考图 @图1..@图N 顺序重排对齐、多余卡片剔除与转场分镜一键清空
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\yinghua-project-cleaner\scripts\clean_yinghua_project.py --project "<工程目录或作品名>" --mode fix
```
