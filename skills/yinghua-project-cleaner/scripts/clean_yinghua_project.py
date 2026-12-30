#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
映画纪年（字字动画）工程参考图 @图1..@图N 顺序重排对齐与转场字卡清理工具
- 重排 reference_items / selected_character_ids / selected_locations / selected_items 严格对齐提示词表头 @图1..@图N
- 剔除角色匹配误塞入的未绑 @图 多余卡片，原样保留实体 JSON 路径字符串防止相对/绝对路径双倍重复
- 精准识别纯 `画面文字【……】` 转场字卡分镜，清空提示词、参考图与时长缓存（严防误删含动作/对白的正片镜）
- 自动探测 127.0.0.1:8766 官方实时接口与 映画纪年.exe 进程状态，确保无损 protocol-4 URL-safe base64 pickle 写回
"""

import argparse
import base64
import json
import ntpath
import os
import pickle
import pickletools
import re
import subprocess
import sys
import tempfile
import types
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Set, Tuple


DEFAULT_WORK_ROOTS = [
    r"E:\映画纪年_8_0_25\工作目录",
    r"D:\映画纪年\工作目录",
]

PROMPT_CACHE_FIELDS = [
    "video_prompt",
    "prompt",
    "processed_prompt",
    "last_processed_prompt",
    "last_gen_prompt",
    "now_gen_prompt",
    "now_processed_prompt",
    "processed_gen_prompt",
    "generating_prompt",
    "generating_gen_prompt",
    "first_frame_prompt",
    "end_frame_prompt",
    "first_frame_ref_prompt",
    "end_frame_ref_prompt",
    "last_gen_paperwork",
    "_infer_thinking_acc",
]


class _ImageViewerData:
    pass


class _AnimatedDiffData:
    pass


class _Img2ImgData:
    pass


_ImageViewerData.__name__ = "ImageViewerData"
_ImageViewerData.__qualname__ = "ImageViewerData"
_ImageViewerData.__module__ = "comm_self.glob"

_AnimatedDiffData.__name__ = "AnimatedDiffData"
_AnimatedDiffData.__qualname__ = "AnimatedDiffData"
_AnimatedDiffData.__module__ = "comm_self.glob"

_Img2ImgData.__name__ = "Img2ImgData"
_Img2ImgData.__qualname__ = "Img2ImgData"
_Img2ImgData.__module__ = "comm_self.glob"


def register_comm_self_stubs() -> None:
    """注册 comm_self.glob 桩类并显式锁定 __module__/__qualname__，确保 protocol-4 pickle 100% 字节级类名一致。"""
    if "comm_self.glob" in sys.modules:
        return
    comm_self = types.ModuleType("comm_self")
    glob_mod = types.ModuleType("comm_self.glob")

    glob_mod.ImageViewerData = _ImageViewerData
    glob_mod.AnimatedDiffData = _AnimatedDiffData
    glob_mod.Img2ImgData = _Img2ImgData
    comm_self.glob = glob_mod
    sys.modules["comm_self"] = comm_self
    sys.modules["comm_self.glob"] = glob_mod


def extract_pickle_globals(raw_bytes: bytes) -> Set[Tuple[str, str]]:
    """解析 pickle 字节流中的全部全局类引用（支持 MEMOIZE / BINGET 追踪），用于写回前后一致性断言。"""
    gs: Set[Tuple[str, str]] = set()
    stack: List[str] = []
    memo: Dict[int, str] = {}
    for op, arg, _ in pickletools.genops(raw_bytes):
        name = op.name
        if name in ("SHORT_BINUNICODE", "BINUNICODE", "UNICODE"):
            stack.append(arg)
        elif name == "MEMOIZE":
            if stack:
                memo[len(memo)] = stack[-1]
        elif name in ("BINPUT", "LONG_BINPUT"):
            if stack:
                memo[int(arg)] = stack[-1]
        elif name in ("BINGET", "LONG_BINGET"):
            stack.append(memo.get(int(arg), f"<memo_{arg}>"))
        elif name == "STACK_GLOBAL":
            cls_name = stack.pop()
            mod_name = stack.pop()
            gs.add((mod_name, cls_name))
            stack.append(f"{mod_name}.{cls_name}")
        elif name == "GLOBAL":
            mod_name, cls_name = str(arg).split(" ", 1)
            gs.add((mod_name, cls_name))
            stack.append(f"{mod_name}.{cls_name}")
    return gs


def resolve_project_dir(project_arg: str, work_root: Optional[str] = None) -> str:
    """支持传入完整工程目录、data.ini 文件路径，或仅传入作品名称自动在工作目录检索。"""
    p = os.path.normpath(project_arg.strip().strip('"').strip("'"))
    if os.path.isfile(p) and os.path.basename(p).lower() == "data.ini":
        return os.path.dirname(p)
    if os.path.isdir(p) and os.path.isfile(os.path.join(p, "data.ini")):
        return p

    roots = [work_root] if work_root else []
    roots.extend(r for r in DEFAULT_WORK_ROOTS if r not in roots)
    candidates: List[str] = []
    for r in roots:
        if not r or not os.path.isdir(r):
            continue
        direct_default = os.path.join(r, "默认", p)
        if os.path.isfile(os.path.join(direct_default, "data.ini")):
            return direct_default
        for cur_root, dirs, files in os.walk(r):
            if "recently_deleted" in cur_root.lower() or "最近删除" in cur_root:
                continue
            if "data.ini" in files and os.path.basename(cur_root) == p:
                candidates.append(cur_root)
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        candidates.sort(key=lambda d: os.path.getmtime(os.path.join(d, "data.ini")), reverse=True)
        return candidates[0]
    raise FileNotFoundError(f"未找到包含 data.ini 的映画纪年工程目录: {project_arg}")


def parse_range_spec(spec: Optional[str], total: int) -> Set[int]:
    """解析分镜范围如 '1-50, 109, 160-189'；为空则覆盖 1..total。"""
    if not spec or not spec.strip():
        return set(range(1, total + 1))
    norm = re.sub(r"[，、；;\s]+", ",", spec.strip())
    norm = norm.replace("~", "-").replace("—", "-").replace("－", "-").replace("至", "-")
    selected: Set[int] = set()
    for part in norm.split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"无效的分镜镜号范围片段: {part!r}")
        a = int(m.group(1))
        b = int(m.group(2) or a)
        if a > b:
            a, b = b, a
        for idx in range(max(1, a), min(total, b) + 1):
            selected.add(idx)
    return selected


def is_pure_transition_card(paperwork: str) -> bool:
    """
    严格判定是否为纯 `画面文字【……】` 转场字卡分镜：
    - 去除空行后，所有非空行均匹配 `^画面文字【[^】]+】[。.]?$`
    - 绝不包含 `▲`、`场景：【`、`人物：【` 或对白引号 `：“`
    """
    text = (paperwork or "").strip()
    if not text:
        return False
    if any(tok in text for tok in ("▲", "场景：【", "人物：【", "：“", ":\"")):
        return False
    non_empty = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not non_empty:
        return False
    return all(bool(re.fullmatch(r"画面文字【[^】]+】[。.]?", ln)) for ln in non_empty)


def load_project_entities(proj_dir: str) -> Dict[str, dict]:
    """每类保留名称与别名的全部候选，引用到冲突项时才跳过该镜。"""
    specs = [
        ("char", "characters.json", "characters", "character_id"),
        ("loc", "locations.json", "locations", "location_id"),
        ("item", "items.json", "items", "item_id"),
    ]
    result = {}
    for kind, filename, list_key, id_key in specs:
        fp = os.path.join(proj_dir, filename)
        by_id: Dict[str, dict] = {}
        candidates: Dict[str, Set[str]] = {}
        duplicate_ids: Set[str] = set()
        if os.path.isfile(fp):
            with open(fp, "r", encoding="utf-8-sig") as f:
                raw = json.load(f)
            entries = raw.get(list_key, []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
            for ent in entries:
                if not isinstance(ent, dict):
                    continue
                raw_id = ent.get(id_key)
                if raw_id is None or raw_id == "":
                    raw_id = ent.get("id")
                eid = str(raw_id).strip() if raw_id is not None else ""
                ename = str(ent.get("name") or "").strip()
                if not eid or not ename:
                    continue
                ref_items = ent.get("reference_items") or []
                raw_path = ""
                if isinstance(ref_items, list) and ref_items and isinstance(ref_items[0], dict):
                    raw_path = str(ref_items[0].get("path") or "").strip()
                elif ent.get("image_path"):
                    raw_path = str(ent.get("image_path")).strip()
                abs_path = ""
                if raw_path:
                    local = raw_path.replace("\\", os.sep).replace("/", os.sep)
                    if ntpath.splitdrive(raw_path)[0]:
                        abs_path = ntpath.normpath(raw_path)
                    else:
                        abs_path = os.path.abspath(os.path.join(proj_dir, local))
                if eid in by_id:
                    duplicate_ids.add(eid)
                else:
                    by_id[eid] = {"id": eid, "name": ename, "path": abs_path, "raw": ent}
                candidates.setdefault(ename, set()).add(eid)
                for key in ("alias", "aliases"):
                    for al in re.split(r"[,，、;；]+", str(ent.get(key) or "")):
                        if al.strip():
                            candidates.setdefault(al.strip(), set()).add(eid)
        result[kind] = {"by_id": by_id, "candidates": candidates, "duplicate_ids": duplicate_ids}
    return result


_HEADER = re.compile(r"^\s*(角色|场景|物品)\s*[：:](.*)$")
_TAG = re.compile(r"[@＠][ \t]*图[ \t]*([0-9]*)")
_KINDS = {"角色": "char", "场景": "loc", "物品": "item"}


def _resolve_ids(raw_name: str, index: dict) -> Set[str]:
    """首选完整角色造型，只有没有直接命中时才尝试原版支持的标注回退。"""
    clean = re.sub(r"（(?:仅电话|仅声音|画外|未入画).*?）$", "", raw_name).strip()
    base = re.sub(r"[（(]?(?:正常装|常服|原装)[）)]?$", "", clean).strip()
    for key in (raw_name, clean, base):
        if key and key in index["candidates"]:
            return index["candidates"][key]
    return set()


def _split_header_tags(line: str) -> List[Tuple[int, str]]:
    """先找所有标签再切片，空名称、残缺标签不能当作不存在。"""
    matches = list(_TAG.finditer(line))
    tags = []
    for i, match in enumerate(matches):
        digits = match.group(1)
        if not digits or digits.startswith("0") or len(digits) > 9:
            raise ValueError(f"无法识别的 @图 编号：{match.group()}")
        end = matches[i + 1].start() if i + 1 < len(matches) else len(line)
        # 顿号仅在标签边界剔除，保留“旧眼镜盒、折叠红包”等原有资产名。
        name = line[match.end():end].strip().rstrip("，,；;、").strip()
        if not name or name[0] in "，,；;、":
            raise ValueError(f"@图{digits} 缺少名称")
        tags.append((int(digits), name))
    return tags


def parse_prompt_ref_tags(prompt_text: str, entities: Dict[str, dict]) -> dict:
    """仅在所有编号、实体和图片一一对应时产生整镜写回计划。"""
    result = {
        "ok": True, "has_header": False, "error": "", "unresolved": [],
        "char_ids": [], "loc_ids": [], "item_ids": [], "ref_items": [], "tag_summary": [],
    }

    def skip(reason: str) -> dict:
        result.update(ok=False, error=reason + "，已保留整镜原引用与勾选")
        return result

    text = (prompt_text or "").strip()
    if not text:
        return result

    headers = {}
    body_numbers = set()
    for line in text.splitlines():
        header = _HEADER.match(line)
        if header:
            label, value = header.groups()
            result["has_header"] = True
            if label in headers:
                return skip(f"提示词表头重复：{label}")
            headers[label] = value
        else:
            # 正文可多次引用同一编号，但不能引用表头未声明的图片。
            for token in _TAG.finditer(line):
                body_numbers.add(token.group(1))

    if headers.keys() != _KINDS.keys():
        return skip("提示词缺少标准『角色：/ 场景：/ 物品：』表头行")

    tags = []
    for label, kind in _KINDS.items():
        try:
            tags.extend((n, kind, name) for n, name in _split_header_tags(headers[label]))
        except ValueError as exc:
            return skip(f"{label}栏{exc}")
    if not tags:
        return skip("正片表头没有可核实的 @图 编号")
    tags.sort(key=lambda row: row[0])
    nums = [n for n, _, _ in tags]
    if nums != list(range(1, len(tags) + 1)):
        return skip(f"@图编号缺失或重复：{nums}")
    missing = body_numbers.difference(map(str, nums))
    if missing:
        return skip("正文图号未在表头声明或缺少编号：" + "、".join("@图" + n for n in sorted(missing)))

    resolved = []
    seen_paths = {}
    for n, kind, raw in tags:
        index = entities[kind]
        # 表头末尾允许列出未绑定的“角色丙（仅电话声）”等说明。
        # 同时命中完整名称和逗号前名称时不能擅自决定取哪一张。
        short = re.split(r"[，,；;]", raw, maxsplit=1)[0].strip()
        ids = _resolve_ids(raw, index) | _resolve_ids(short, index)
        if ids and "、" in short:
            # 若“甲、乙”与“甲”均在库中，不能猜测顿号究竟属于名称还是分隔符。
            ids |= _resolve_ids(short.split("、", 1)[0].strip(), index)
        tag = f"@图{n} {raw}"
        if not ids:
            result["unresolved"].append(f"{tag}（未匹配资产）")
            continue
        if len(ids) != 1 or ids & index["duplicate_ids"]:
            detail = "、".join(sorted(ids))
            result["unresolved"].append(f"{tag}（名称、别名或 ID 冲突，候选 ID：{detail}）")
            continue
        eid = next(iter(ids))
        ent = index["by_id"][eid]
        if not ent["path"]:
            result["unresolved"].append(f"{tag}（资产未绑定图片路径）")
            continue
        path_key = ntpath.normcase(ntpath.normpath(ent["path"]))
        if path_key in seen_paths:
            # 删除重复标签会移动后续 @图 序号，无法安全地局部去重。
            result["unresolved"].append(f"{tag} 与 {seen_paths[path_key]} 指向同一张图片")
            continue
        seen_paths[path_key] = tag
        resolved.append((kind, ent, n))

    if result["unresolved"]:
        return skip("参考图无法唯一对齐：" + "；".join(result["unresolved"]))
    for kind, ent, n in resolved:
        result[f"{kind}_ids"].append(ent["id"])
        result["ref_items"].append({"path": ent["path"], "media_type": "image"})
        result["tag_summary"].append(f"@图{n} {ent['name']}")
    return result


def check_app_and_api_state(proj_dir: str) -> dict:
    """探测 127.0.0.1:8766 官方接口与 映画纪年.exe 运行状态。"""
    api_online = False
    project_loaded_in_api = False
    norm_target = os.path.normcase(os.path.normpath(proj_dir))

    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8766/v1/tools/call",
            data=json.dumps({"name": "zzdh_connection_status", "arguments": {}}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            api_online = True
            res_obj = payload.get("result") if isinstance(payload.get("result"), dict) else payload
            cur_p = str(res_obj.get("current_project") or "")
            loaded_p = res_obj.get("loaded_projects") or []
            all_p = [cur_p] + (loaded_p if isinstance(loaded_p, list) else [])
            for p in all_p:
                if p and os.path.normcase(os.path.normpath(str(p))) == norm_target:
                    project_loaded_in_api = True
                    break
    except Exception:
        api_online = False

    exe_running = False
    if os.name == "nt":
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq 映画纪年.exe", "/NH"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            if "映画纪年.exe" in out:
                exe_running = True
        except Exception:
            pass

    return {
        "api_online": api_online,
        "project_loaded_in_api": project_loaded_in_api,
        "exe_running": exe_running,
        "app_running_warning": bool(exe_running and not project_loaded_in_api),
    }


def push_live_api_update(unique_name: str, is_transition_clear: bool, char_ids: List[str], loc_ids: List[str], item_ids: List[str]) -> bool:
    """当 127.0.0.1:8766 在线且已加载目标工程时，同步调用官方接口刷新软件内存。"""
    def _call(tool_name: str, args: dict) -> None:
        req = urllib.request.Request(
            "http://127.0.0.1:8766/v1/tools/call",
            data=json.dumps({"name": tool_name, "arguments": args}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()

    try:
        if is_transition_clear:
            _call("zzdh_update_video_prompt", {"unique_name": unique_name, "video_prompt": ""})
            _call("zzdh_update_prompt", {"unique_name": unique_name, "prompt": ""})
            _call("zzdh_set_panel_entity_selections", {
                "unique_name": unique_name,
                "character_ids": [],
                "location_ids": [],
                "item_ids": [],
            })
        else:
            _call("zzdh_set_panel_entity_selections", {
                "unique_name": unique_name,
                "character_ids": char_ids,
                "location_ids": loc_ids,
                "item_ids": item_ids,
            })
        return True
    except Exception:
        return False


def process_project(
    proj_dir: str,
    mode: str = "check",
    range_spec: Optional[str] = None,
    align_refs: bool = True,
    clear_transitions: bool = True,
    skip_env_probe: bool = False,
) -> dict:
    register_comm_self_stubs()
    data_path = os.path.join(proj_dir, "data.ini")
    if not os.path.isfile(data_path):
        raise FileNotFoundError(f"data.ini 不存在: {data_path}")

    entities = load_project_entities(proj_dir)
    env_state = {"api_online": False, "project_loaded_in_api": False, "exe_running": False, "app_running_warning": False}
    if not skip_env_probe:
        env_state = check_app_and_api_state(proj_dir)

    with open(data_path, "r", encoding="utf-8") as f:
        raw_lines = f.readlines()

    # 第一遍计数活跃分镜总数，以便解析 range_spec
    active_total = 0
    in_sec = False
    for line in raw_lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_sec = (s == "[image_viewer]")
            continue
        if in_sec and "=" in line:
            _, v = line.split("=", 1)
            obj = pickle.loads(base64.urlsafe_b64decode(v.strip()))
            if not getattr(obj, "deleted", False):
                active_total += 1

    selected_indices = parse_range_spec(range_spec, active_total)

    active_idx = 0
    in_sec = False
    out_lines: List[str] = []

    transition_total_in_range = 0
    transitions_cleared: List[dict] = []
    transitions_already_clean: List[int] = []

    refs_aligned: List[dict] = []
    refs_already_aligned: List[int] = []
    unresolved_warnings: List[dict] = []

    for line in raw_lines:
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_sec = (s == "[image_viewer]")
            out_lines.append(line)
            continue

        if in_sec and "=" in line:
            k, v = line.split("=", 1)
            k_clean = k.strip()
            orig_bytes = base64.urlsafe_b64decode(v.strip())
            obj = pickle.loads(orig_bytes)

            if not getattr(obj, "deleted", False):
                active_idx += 1
                if active_idx not in selected_indices:
                    out_lines.append(line)
                    continue

                pw = (getattr(obj, "paperwork", "") or "").strip()
                changed = False

                # 分支 1：纯 `画面文字【……】` 转场字卡分镜
                if is_pure_transition_card(pw):
                    transition_total_in_range += 1
                    if clear_transitions:
                        had_prompt = any(bool((getattr(obj, pf, "") or "").strip()) for pf in PROMPT_CACHE_FIELDS)
                        had_refs = bool(
                            (getattr(obj, "reference_items", []) or [])
                            or (getattr(obj, "selected_character_ids", []) or [])
                            or (getattr(obj, "selected_locations", []) or [])
                            or (getattr(obj, "selected_items", []) or [])
                            or hasattr(obj, "scene_duration")
                        )
                        if had_prompt or had_refs:
                            transitions_cleared.append({
                                "shot_no": active_idx,
                                "unique_name": k_clean,
                                "paperwork": pw,
                                "old_ref_count": len(getattr(obj, "reference_items", []) or []),
                                "old_prompt_len": len((getattr(obj, "video_prompt", "") or getattr(obj, "prompt", "") or "").strip()),
                            })
                            if mode == "fix":
                                for pf in PROMPT_CACHE_FIELDS:
                                    if hasattr(obj, pf):
                                        setattr(obj, pf, "")
                                obj.reference_items = []
                                obj.selected_character_ids = []
                                obj.selected_locations = []
                                obj.selected_items = []
                                if hasattr(obj, "scene_duration"):
                                    delattr(obj, "scene_duration")
                                if env_state["project_loaded_in_api"]:
                                    push_live_api_update(k_clean, True, [], [], [])
                                changed = True
                        else:
                            transitions_already_clean.append(active_idx)
                # 分支 2：正片剧情分镜 -> 按提示词 @图1..@图N 重排参考图卡片并剔除多余卡片
                elif align_refs:
                    vp = (getattr(obj, "video_prompt", "") or "").strip()
                    active_prompt = vp if vp else (getattr(obj, "prompt", "") or "").strip()
                    if active_prompt:
                        parsed = parse_prompt_ref_tags(active_prompt, entities)
                        if not parsed["ok"]:
                            if parsed["has_header"] or _TAG.search(active_prompt):
                                unresolved_warnings.append({
                                    "shot_no": active_idx,
                                    "unique_name": k_clean,
                                    "error": parsed["error"],
                                    "unresolved": parsed["unresolved"],
                                })
                        elif parsed["has_header"]:
                            cur_chars = [str(x) for x in (getattr(obj, "selected_character_ids", []) or [])]
                            cur_locs = [str(x) for x in (getattr(obj, "selected_locations", []) or [])]
                            cur_items = [str(x) for x in (getattr(obj, "selected_items", []) or [])]
                            cur_refs = getattr(obj, "reference_items", []) or []

                            exp_chars = parsed["char_ids"]
                            exp_locs = parsed["loc_ids"]
                            exp_items = parsed["item_ids"]
                            exp_refs = parsed["ref_items"]

                            dur_m = re.match(r"^总时长[：:]\s*约?(\d+)\s*秒", active_prompt)
                            exp_dur = int(dur_m.group(1)) if dur_m else None
                            dur_diff = bool(exp_dur is not None and getattr(obj, "scene_duration", None) != exp_dur)

                            if (cur_chars != exp_chars or cur_locs != exp_locs or cur_items != exp_items or cur_refs != exp_refs or dur_diff):
                                old_names = (
                                    [entities["char"]["by_id"].get(cid, {}).get("name", f"char_{cid}") for cid in cur_chars]
                                    + [entities["loc"]["by_id"].get(lid, {}).get("name", f"loc_{lid}") for lid in cur_locs]
                                    + [entities["item"]["by_id"].get(iid, {}).get("name", f"item_{iid}") for iid in cur_items]
                                )
                                refs_aligned.append({
                                    "shot_no": active_idx,
                                    "unique_name": k_clean,
                                    "old_ref_card_count": len(cur_refs),
                                    "new_ref_card_count": len(exp_refs),
                                    "old_entity_order": old_names,
                                    "new_tag_order": parsed["tag_summary"],
                                })
                                if mode == "fix":
                                    obj.selected_character_ids = exp_chars
                                    obj.selected_locations = exp_locs
                                    obj.selected_items = exp_items
                                    obj.reference_items = exp_refs
                                    if exp_dur is not None:
                                        obj.scene_duration = exp_dur
                                    if env_state["project_loaded_in_api"]:
                                        push_live_api_update(k_clean, False, exp_chars, exp_locs, exp_items)
                                    changed = True
                            else:
                                refs_already_aligned.append(active_idx)

                if mode == "fix" and changed:
                    new_bytes = pickle.dumps(obj, protocol=4)
                    orig_globals = extract_pickle_globals(orig_bytes)
                    new_globals = extract_pickle_globals(new_bytes)
                    if new_globals != orig_globals:
                        raise RuntimeError(
                            f"镜号 #{active_idx} 序列化类签名不一致: {orig_globals} -> {new_globals}"
                        )
                    b64_str = base64.urlsafe_b64encode(new_bytes).decode("ascii")
                    out_lines.append(f"{k_clean} = {b64_str}\n")
                    continue

        out_lines.append(line)

    if mode == "fix" and (transitions_cleared or refs_aligned):
        with open(data_path, "w", encoding="utf-8", newline="") as f:
            f.writelines(out_lines)

        # 写后全量反序列化往返校验
        with open(data_path, "r", encoding="utf-8") as f:
            verify_lines = f.readlines()
        v_active = 0
        in_sec = False
        for line in verify_lines:
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                in_sec = (s == "[image_viewer]")
                continue
            if in_sec and "=" in line:
                _, v = line.split("=", 1)
                o = pickle.loads(base64.urlsafe_b64decode(v.strip()))
                if not getattr(o, "deleted", False):
                    v_active += 1
        if v_active != active_total:
            raise RuntimeError(f"写后复检分镜总数异常: {v_active} != {active_total}")

    return {
        "ok": True,
        "mode": mode,
        "project_dir": proj_dir,
        "data_ini_path": data_path,
        "total_active_shots": active_total,
        "checked_range_count": len(selected_indices),
        "refs_aligned_count": len(refs_aligned),
        "refs_aligned_shot_numbers": [x["shot_no"] for x in refs_aligned],
        "refs_already_aligned_count": len(refs_already_aligned),
        "transition_cards_total": transition_total_in_range,
        "transitions_cleared_count": len(transitions_cleared),
        "transitions_cleared_shot_numbers": [x["shot_no"] for x in transitions_cleared],
        "transitions_already_clean_count": len(transitions_already_clean),
        "unresolved_warning_count": len(unresolved_warnings),
        "unresolved_warnings": unresolved_warnings,
        "env_state": env_state,
        "refs_aligned_preview": refs_aligned[:25],
        "transitions_cleared_preview": transitions_cleared[:25],
    }


def run_self_test() -> int:
    """内置确定性沙盒自检：覆盖错位重排、多余卡剔除、带顿号道具名解析、双路径去重、纯转场清空、混排正片保护、未命中资产跳过与无损序列化。"""
    register_comm_self_stubs()
    from comm_self.glob import AnimatedDiffData, ImageViewerData, Img2ImgData

    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "characters.json"), "w", encoding="utf-8") as f:
            json.dump({
                "next_character_id": 10,
                "characters": [
                    {"character_id": "1", "name": "角色甲", "alias": "甲甲", "reference_items": [{"path": "character_images/c1.png", "media_type": "image"}]},
                    {"character_id": "2", "name": "角色乙（医院）", "alias": "", "reference_items": [{"path": os.path.join(tmp, "character_images", "c2.png"), "media_type": "image"}]},
                    {"character_id": "3", "name": "角色丙", "alias": "", "reference_items": [{"path": "character_images/c3.png", "media_type": "image"}]},
                ],
            }, f, ensure_ascii=False)
        with open(os.path.join(tmp, "locations.json"), "w", encoding="utf-8") as f:
            json.dump({
                "next_location_id": 5,
                "locations": [
                    {"location_id": "10", "name": "某医院单人病房", "alias": "", "reference_items": [{"path": "location_images/l10.png", "media_type": "image"}]},
                ],
            }, f, ensure_ascii=False)
        with open(os.path.join(tmp, "items.json"), "w", encoding="utf-8") as f:
            json.dump({
                "next_item_id": 5,
                "items": [
                    {"item_id": "20", "name": "旧眼镜盒、折叠红包与小布零钱包", "alias": "", "reference_items": [{"path": "item_images/i20.png", "media_type": "image"}]},
                ],
            }, f, ensure_ascii=False)

        def make_panel(uid: str, pw: str, vp: str, cids, lids, iids, refs, dur=None):
            o = ImageViewerData()
            o.unique_name = uid
            o.paperwork = pw
            o.video_prompt = vp
            o.prompt = ""
            o.selected_character_ids = list(cids)
            o.selected_locations = list(lids)
            o.selected_items = list(iids)
            o.reference_items = list(refs)
            o.deleted = False
            o.video_prompt_mode = True
            o.animatediff_data = AnimatedDiffData()
            o.img2img_data = Img2ImgData()
            if dur is not None:
                o.scene_duration = dur
            return f"{uid} = {base64.urlsafe_b64encode(pickle.dumps(o, protocol=4)).decode('ascii')}\n"

        # 镜 1：参考图颠倒 (c1 在前 c2 在后 + 多余电话角色 c3 + 双倍重复路径) + 带顿号道具名
        p1 = make_panel(
            "shot1",
            "场景：【内 某医院单人病房｜冬｜下午｜柔光】\n▲测试正片",
            "总时长：约23秒\n角色：@图1  角色乙（医院），@图2  角色甲，角色丙（仅电话声）\n场景：@图3  某医院单人病房\n物品：@图4  旧眼镜盒、折叠红包与小布零钱包，木桌",
            ["1", "2", "3"],
            ["10"],
            ["20"],
            [{"path": "character_images/c1.png", "media_type": "image"}, {"path": "character_images/c1.png", "media_type": "image"}],
        )
        # 镜 2：纯转场字卡，带残留提示词和参考图
        p2 = make_panel(
            "shot2",
            "画面文字【次日清晨，某便利店门前】。",
            "角色：无\n场景：@图1  某医院单人病房\n物品：无",
            [],
            ["10"],
            [],
            [{"path": "location_images/l10.png", "media_type": "image"}],
            dur=4,
        )
        # 镜 3：含画面文字但同时含 ▲ 动作的正片镜（绝不能当转场误清空，且绝对路径已对齐时零改动！）
        p3 = make_panel(
            "shot3",
            "画面文字【回忆】。\n▲角色甲推门走入病房。",
            "总时长：约12秒\n角色：@图1  角色甲\n场景：@图2  某医院单人病房\n物品：无",
            ["1"],
            ["10"],
            [],
            [
                {"path": os.path.join(tmp, "character_images", "c1.png"), "media_type": "image"},
                {"path": os.path.join(tmp, "location_images", "l10.png"), "media_type": "image"},
            ],
            dur=12,
        )
        # 镜 4：提示词含未建档角色，必须告警且保留原参考图不瞎删
        p4 = make_panel(
            "shot4",
            "▲未建档角色测试",
            "角色：@图1  未建档神秘人\n场景：@图2  某医院单人病房\n物品：无",
            ["1"],
            ["10"],
            [],
            [{"path": os.path.join(tmp, "character_images", "c1.png"), "media_type": "image"}],
        )
        # 镜 5：用户在角色行末尾补加跨行 @图3 角色甲正常装（编号集合 1..3 完整，自动按编号排到 @图3 并回退匹配『角色甲』）
        p5 = make_panel(
            "shot5",
            "▲跨行补加编号测试",
            "角色：@图1  角色乙（医院），@图3  角色甲正常装\n场景：@图2  某医院单人病房\n物品：无",
            ["1", "2"],
            ["10"],
            [],
            [{"path": "character_images/c1.png", "media_type": "image"}],
        )

        with open(os.path.join(tmp, "data.ini"), "w", encoding="utf-8") as f:
            f.write("[image_viewer]\n" + p1 + p2 + p3 + p4 + p5)

        chk = process_project(tmp, mode="check", skip_env_probe=True)
        assert chk["refs_aligned_shot_numbers"] == [1, 5], f"check aligned mismatch: {chk}"
        assert chk["transitions_cleared_shot_numbers"] == [2], f"check transitions mismatch: {chk}"
        assert chk["unresolved_warning_count"] == 1 and chk["unresolved_warnings"][0]["shot_no"] == 4, f"check warn mismatch: {chk}"

        fix = process_project(tmp, mode="fix", skip_env_probe=True)
        assert fix["refs_aligned_shot_numbers"] == [1, 5]
        assert fix["transitions_cleared_shot_numbers"] == [2]

        # 二次复检应全部归零（除未建档告警镜 4 原样保留）
        chk2 = process_project(tmp, mode="check", skip_env_probe=True)
        assert chk2["refs_aligned_count"] == 0, f"post-fix aligned not 0: {chk2}"
        assert chk2["transitions_cleared_count"] == 0, f"post-fix transitions not 0: {chk2}"
        assert chk2["transitions_already_clean_count"] == 1

    print(json.dumps({"self_test": "PASSED", "checks": 7}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="映画纪年工程参考图 @图 顺序对齐与转场字卡清理工具")
    parser.add_argument("--project", help="映画纪年工程目录路径、data.ini 路径或作品名称")
    parser.add_argument("--work-root", help="可选：映画纪年工作目录根路径（当 --project 传作品名时使用）")
    parser.add_argument("--mode", choices=["check", "fix"], default="check", help="check=仅扫描预览，fix=执行写回")
    parser.add_argument("--range", dest="range_spec", help="可选：指定分镜镜号范围，如 '1-50,109'")
    parser.add_argument("--no-align-refs", action="store_true", help="跳过正片参考图 @图 顺序对齐")
    parser.add_argument("--no-clear-transitions", action="store_true", help="跳过转场字卡清空")
    parser.add_argument("--json-out", help="可选：将完整报告保存至指定 JSON 文件")
    parser.add_argument("--self-test", action="store_true", help="运行内置沙盒自检")

    args = parser.parse_args()
    if args.self_test:
        return run_self_test()

    if not args.project:
        parser.error("必须提供 --project <工程路径或作品名>（或使用 --self-test）")

    proj_dir = resolve_project_dir(args.project, args.work_root)
    report = process_project(
        proj_dir=proj_dir,
        mode=args.mode,
        range_spec=args.range_spec,
        align_refs=not args.no_align_refs,
        clear_transitions=not args.no_clear_transitions,
    )

    if args.json_out:
        out_p = os.path.abspath(args.json_out)
        os.makedirs(os.path.dirname(out_p), exist_ok=True)
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
