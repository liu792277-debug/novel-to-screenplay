# 长篇小说转 AI 漫剧剧本工作台（V72.15 终极整合版）

本插件是一套面向 AI 漫剧全流程生产的端到端工程工作台，以**核心六条（最高执行原则）＋三条落地铁律＋双模式分工（小说转剧本 / 已有剧本润色）**为统领，贯通**前置合规与去套路扫描 → 阶段一戏剧化精修 → 阶段二 V72 清爽表头剧本转化与润色 → 角色/场景/道具三大生图 JSON 提取 → 映画纪年工程后处理**全链路。

---

## 一、 最高创作总纲（核心六条 ＋ 三条铁律）

> **所有剧本创作与润色规则一律服从核心六条；与后续细则冲突时，以核心六条为准。禁止为凑字数、时长、动作扩写或对白密度强行增加剧情、对白与无意义动作；原文已自然完整时直接保留，不得削弱原设定与战斗强度。**

1. **剧情不变**：保留原剧情走向、事件顺序、节奏、冲突及爽点。
2. **语言直白**：将晦涩文言、书面定语堆砌及刻意端着的戏曲腔词改得通俗自然，保留题材本味。
3. **对白适量**：原有对白优先，核心信息 100% 保留、允许顺口优化措辞，仅在交流断层时适当补充，不疯狂加戏。
4. **动作清晰**：重要战斗完整描写、普通动作简洁利落；**同一主体连贯动作放单条 `▲` 内用短句写顺，切换人物主体或空间方位镜头时另起一条 `▲`**，允许按画面节奏连续推进纯动作。
5. **检查逻辑**：修正重复、错别字、说话人归属错误、数值矛盾及明显空间错误，不擅改设定。
6. **格式不变**：采用 V72 两行清爽表头（`场景：`＋`人物：`），表头保留资产全称顿号罗列以便工程绑卡、正文与对白可简化重复前缀；站位与动作直接写进下方 `▲`，全文零空行。

**三条落地铁律**：
- **原文质量判断**：原文已经自然、清晰、完整的部分直接保留，不为改而改；
- **信息保真保护**：人物身份、境界等级、物品品质、数量、价格、技能名、特效形态、战斗结果必须准确保留；
- **双模式分工**：**小说转剧本**允许补充必要视听表现并清零概括叙述；**已有剧本润色**仅优化语言、动作描述与逻辑，严控新增内容。

---

## 二、 严格分步标准作业流（SOP）

1. **第 0 关（Stage 0）：剧名/题材去套路风向评估、现实别名、防侵权与合规扫描**
   - 落实红果 2026-12 治理新规（去噱头剧名、预警 `霸总/重生/逆袭/甜宠/穿越` 五类算法降权套路、禁越线卖点、对齐九大鼓励方向与正向落点）、版权中心未成年高标准保护、字节短剧底线及著作权防换皮抄袭；
   - 自动扫描并输出确认表，用户确认后存入 `01_合规与现实别名映射表.json`。
2. **第 1 关（Stage 1）：原文戏剧化精修（独立输出精修小说正文）**
   - 消除上帝视角与概括叙述、还原直接对白、展开详细闪回、演活悬浮多动作多表情 `系统精灵`、保留真实文化典故与硬核专业知识；运行 `validate_stage1.py` 校验后停下供用户确认锁定。
3. **第 2 关（Stage 2）：V72 漫剧剧本转化 / 已有剧本润色 ＋ 资产建档 ＋ 全维质检**
   - 输出 **V72 两行清爽表头（含四格场景＋季节死锁）** ＋ **20—30 秒自然气口切分** ＋ **双 `_::~RECORD::~_` 独立转场与闪回**剧本；
   - **完整保留五大工程底座**：① 有对白必独立标准名建档（表头全称绑卡＋正文简称清爽，严禁群体发声）；② 无对白背景群像千人千面（≥4 种脸型与胖瘦年龄错位反克隆）；③ 全局场景名与季节一致性三道锁（≥4 字、雪停续写覆雪）；④ 平台合规、视觉零五角星/国旗/军警/Logo 与道具纸币/练功券保护；⑤ 零空行 V72 规范格式；
   - 运行 `extract_assets.py` 与 `validate_screenplay.py` 修正至 `ok: true`（0 errors）后交付。
4. **第 3 关（子路由 C1/C2/C3 & D）：三大生图 JSON 提取与映画纪年工程清理**
   - **C1 `character-sheet-extractor`**：角色与 4—6 人千人千面群像纯视觉设定图 JSON（零文字零乱码、零明星肖像/声线侵权、同人多造型 `name` 必区分且同龄音色锁死、`aliases` 非必要留空零冲突）；
   - **C2 `scene-asset-extractor`**：四机位平视场景拆分 JSON（物理空间＋重大外观变化拆分、纯空镜零人物动物、允许剧情必需环境实体文字、禁画外杂字与军警/五角星）；
   - **C3 `prop-asset-extractor`**：一物一卡重要道具 JSON（严禁拼盘组合、现实品牌去 Logo 保形、真币改道具纸币/练功券、禁五角星/国旗/军警）；
   - **D `yinghua-project-cleaner`**：按正片提示词 `@图1..@图N` 重排映画纪年工程参考图卡片、剔除多余卡与重复路径、一键清空纯 `画面文字【……】` 转场分镜。

---

## 三、 目录结构说明

- `AGENTS.md`：本工作区全局执行铁律
- `plugin/`：完整插件源码（同步部署至 Antigravity 本地插件目录，并打包至 `dist/`）
  - `skills/novel-workflow-router/`：总控分步路由与前置合规扫描技能
  - `skills/stage1-novel-refinement/`：第一阶段网文戏剧化精修技能
  - `skills/stage2-screenplay-v72/`：第二阶段漫剧剧本转化与润色主技能、承接债务与系统十二功能补遗库、资产/连续性参考规范与全部 Python 校验脚本
  - `skills/character-sheet-extractor/`：【子路由 C1】角色与千人千面群像生图 JSON 提取技能
  - `skills/scene-asset-extractor/`：【子路由 C2】场景背景提取与拆分 JSON 提取技能
  - `skills/prop-asset-extractor/`：【子路由 C3】一物一卡重要道具去商标保形 JSON 提取技能
  - `skills/yinghua-project-cleaner/`：【子路由 D】映画纪年工程 `@图` 重排与转场字卡清理技能
  - `skills/v67-screen-transition/`：双 RECORD 独立画面文字与详细闪回转场规范
- `standalone-prompts/`：六份独立 Markdown 提示词文件（`00` 前置扫描、`01` 阶段一精修、`02` 阶段二转剧本与润色、`03` 角色提取、`04` 场景提取、`05` 重要物品提取）
- `project-template/`：每开一本新小说直接复制使用的标准项目文件夹模板
- `dist/长篇小说转剧本_V72_终极整合完整包.zip`：标准跨平台插件包

---

## 四、 配套 Python 命令行工具速查

```powershell
# 1. Stage 0 前置现实地名、现实别名、违规词与原文台词基线扫描
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\scan_compliance.py <原文.txt> --compliance <映射表.json>

# 2. Stage 1 精修小说稿质检（查章节分隔、合规残留、机械音、概括句与核心信息留存）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\validate_stage1.py <精修稿.txt> --source <原文.txt> --compliance <映射表.json>

# 3. Stage 2 剧本全维质检（查两行清爽表头、全局场景与季节锁死、双RECORD转场、有对白必独立建档、表头全称与正文简称归并、合规与零空行）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\validate_screenplay.py <剧本正式稿.txt> --source <精修稿.txt> --compliance <映射表.json>

# 4. 同地过长 RECORD 自然气口智能切分工具（可选，自动补全两行清爽表头）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\smart_split_records.py <剧本正式稿.txt> --output <切分后剧本.txt>

# 5. 自动提取/核验《单人角色 + 高差异化背景群像 + 全局标准场景资产建档表》（自动归并正文简称至表头全称）
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\stage2-screenplay-v72\scripts\extract_assets.py <剧本正式稿.txt> --title "项目名" --output <资产表.md> --json-export <资产包.json>

# 6. 映画纪年工程参考图 @图1..@图N 顺序重排对齐、多余卡片剔除与转场分镜一键清空
& "C:\Users\25489\AppData\Local\Python\bin\python.exe" plugin\skills\yinghua-project-cleaner\scripts\clean_yinghua_project.py --project "<工程目录或作品名>" --mode fix
```
