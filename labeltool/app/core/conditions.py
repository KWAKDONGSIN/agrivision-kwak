# -*- coding: utf-8 -*-
"""실험 조건표 읽기 — 261129 E11 (라벨링 비용 실험 준비)

`paths.CONDITIONS_FILE`(기본 app/config/conditions.json) 은 scripts/assign_conditions.py 가 만든다.
꼴: {"seed": 3407, "conditions": [...], "groups": {과일: {묶음: 조건}}, "photo_group": {과일: {stem: 묶음}}}
- 사진 → 묶음 → 조건. photo_group 에 없는 사진은 stem 자체를 묶음 이름으로 본다.
- 파일이 없거나 못 읽거나 그 사진이 표에 없으면 "unassigned" (화면·저장은 예전과 같다).
- 읽기만 한다. 파일이 바뀌면(mtime) 다시 읽는다.
- 261202 s7: 검토 방식(review_mode = full · suspect_only)을 조건 **옆에** 붙일 수 있다(condition 값은 그대로).
  꼴: 표 맨 위 "review_mode": "full"(전부 같게) 또는 "review_modes": {과일: {묶음: "suspect_only"}}(묶음마다).
  없으면 ""(정하지 않음 — 화면은 예전과 같다).
"""

from __future__ import annotations
from typing import Any
import json
import os
import threading

from core import paths

CONDITIONS = ("none", "sam", "yolo", "yolo+sam")
UNASSIGNED = "unassigned"
REVIEW_MODES = ("full", "suspect_only")     # 261202 s7: 전부 보기 · 의심 열매만 보기
_cache = {"key": None, "data": None}
_guard = threading.Lock()


def _load() -> Any:
    """조건표(dict) — 없거나 깨졌으면 None."""
    p = paths.CONDITIONS_FILE
    try:
        st = os.stat(p)
    except OSError:
        return None
    key = (p, st.st_mtime_ns, st.st_size)
    with _guard:
        if _cache["key"] == key:
            return _cache["data"]
    try:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = None
    except (OSError, ValueError):
        data = None
    with _guard:
        _cache["key"], _cache["data"] = key, data
    return data


def active() -> bool:
    """조건표 파일이 있고 읽힌다 = 실험 중."""
    return _load() is not None


def condition_of(fruit: str, stem: str) -> str:
    """이 사진의 조건(none·sam·yolo·yolo+sam) — 모르면 "unassigned"."""
    data = _load()
    if not data:
        return UNASSIGNED
    group = ((data.get("photo_group") or {}).get(fruit) or {}).get(stem, stem)
    cond = ((data.get("groups") or {}).get(fruit) or {}).get(group)
    return cond if cond in CONDITIONS else UNASSIGNED


def review_mode_of(fruit: str, stem: str) -> str:
    """261202 s7: 이 사진에 정해 둔 검토 방식(full · suspect_only) — 정하지 않았으면 ""."""
    data = _load()
    if not data:
        return ""
    group = ((data.get("photo_group") or {}).get(fruit) or {}).get(stem, stem)
    mode = ((data.get("review_modes") or {}).get(fruit) or {}).get(group)
    if mode in REVIEW_MODES:
        return mode
    mode = data.get("review_mode")
    return mode if mode in REVIEW_MODES else ""
