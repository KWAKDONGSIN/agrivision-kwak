# -*- coding: utf-8 -*-
"""같은 사진을 두 사람이 고칠 때 «나중 사람이 말없이 덮어쓰기» 막기 — 작성: 2026-12-02 (261202 s0-a)

왜 있나
  사람 A 와 B 가 같은 사진을 열어 각자 고친 뒤 저장하면, 나중에 누른 사람이 앞사람 것을
  **아무 말 없이** 덮어썼다(Z3 교차검토 §1-E · 작업기록 «5. 미결 쟁점»). 그림판의 «같은 사진을
  먼저 연 사람이 있습니다» 알림(T04, presence)은 알려 주기만 하고 막지는 않는다.

어떻게
  · 사진의 «버전»(edit_ver) = 사람이 고친 파일 셋(마스크 수정본·번호 수정본·상자)의 stat 지문
    (inode·mtime_ns·크기). 파일을 열지 않으므로 싸다. 셋 중 하나라도 새로 저장되면 값이 바뀐다.
  · /api/item 이 이 값을 준다(photos.py). 화면은 사진을 열 때 받아 두었다가 저장 요청에
    `base_ver` 로 같이 보낸다.
  · 저장 주소(아래 GUARDED)는 요청을 처리하기 **전에** 사진별 자물쇠를 잡고 지금 버전과 비교한다 —
    다르면 **409** «다른 사람이 먼저 저장했습니다. 새로 불러온 뒤 다시 하세요» 로 거절한다(파일은 그대로).
    같으면 그대로 처리하고, 성공한 답에 **새 버전**(edit_ver)을 붙여 준다(그림판처럼 마스크→번호→상자를
    이어서 저장하는 화면은 받은 새 버전으로 다음 요청을 보낸다).
  · `base_ver` 를 안 보내거나 빈 글자면 **예전과 똑같이** 저장한다(예전 화면·스크립트·시험이 그대로 돈다).
  · /api/save 는 그림을 쓰는 action(fixed·ai)만 본다. 판정만 바꾸는 ok·flag·exclude 는 버전을 안 본다.

자물쇠
  사진별 «ver:과일:사진» 자물쇠 하나를 요청 처리 **앞에서 잡고 끝난 뒤(teardown) 놓는다**. 그래서
  «비교 → 쓰기 → 새 버전 재기» 가 한 덩어리다. 저장 주소마다 원래 쓰던 자물쇠(mask:·inst:·boxes:)는
  그 안쪽에서 그대로 잡힌다 — 늘 «ver 먼저, 안쪽 나중» 순서라 서로 엉키지(교착) 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any

from flask import g, jsonify, request

from core.paths import FRUITS, box_json_path, fixed_path, inst_fixed_path, stem_set
from core.util import lock_for

CONFLICT_MSG = "다른 사람이 먼저 저장했습니다. 새로 불러온 뒤 다시 하세요."

# 주소 → 버전을 볼 action(None = 모든 요청)
GUARDED = {
    "/api/save": ("fixed", "ai"),
    "/api/save_instances": None,
    "/api/boxes": None,
    "/api/revert": None,
    "/api/revert_instances": None,
}


def edit_ver(fruit: str, stem: str) -> str:
    """사진의 버전 — 사람이 고친 파일 셋의 stat 지문(없는 파일은 «-»)."""
    parts = []
    for p in (fixed_path(fruit, stem), inst_fixed_path(fruit, stem), box_json_path(fruit, stem)):
        try:
            st = os.stat(p)
            parts.append("%d:%d:%d" % (st.st_ino, st.st_mtime_ns, st.st_size))
        except OSError:
            parts.append("-")
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _target() -> Any:
    """이 요청이 버전을 볼 저장 요청이면 (과일, 사진, 보낸 버전) — 아니면 None."""
    if request.method != "POST" or request.path not in GUARDED:
        return None
    d = request.get_json(force=True, silent=True)
    if not isinstance(d, dict):
        return None
    fruit, stem = d.get("fruit"), d.get("stem")
    if not isinstance(fruit, str) or not isinstance(stem, str) or fruit not in FRUITS:
        return None
    try:
        if stem not in stem_set(fruit):
            return None                      # 이상한 사진 이름은 원래 처리(check → 404)에 맡긴다
    except Exception:
        return None
    acts = GUARDED[request.path]
    base = d.get("base_ver")
    check = (acts is None or d.get("action") in acts) and isinstance(base, str) and base != ""
    return fruit, stem, (base if check else None)


def register(app: Any, ctx: Any) -> None:
    """저장 주소 앞뒤에 버전 검사를 붙인다(주소를 새로 만들지 않는다)."""

    @app.before_request
    def _ver_before():
        t = _target()
        if t is None:
            return None
        fruit, stem, base = t
        lk = lock_for("ver:%s:%s" % (fruit, stem))
        lk.acquire()
        g._ver_lock = lk
        g._ver_key = (fruit, stem)
        if base is not None:
            cur = edit_ver(fruit, stem)
            if cur != base:
                return jsonify({"ok": False, "error": CONFLICT_MSG, "msg": CONFLICT_MSG,
                                "conflict": True, "edit_ver": cur}), 409
        return None

    @app.after_request
    def _ver_after(resp):
        key = getattr(g, "_ver_key", None)
        if key is None or resp.status_code != 200 or resp.mimetype != "application/json":
            return resp
        try:
            body = json.loads(resp.get_data(as_text=True))
            if isinstance(body, dict) and body.get("ok"):
                body["edit_ver"] = edit_ver(*key)          # 자물쇠를 아직 쥔 채로 잰다
                resp.set_data(json.dumps(body, ensure_ascii=False))
        except Exception:
            pass
        return resp

    @app.teardown_request
    def _ver_teardown(_exc):
        lk = getattr(g, "_ver_lock", None)
        if lk is not None:
            g._ver_lock = None
            try:
                lk.release()
            except RuntimeError:
                pass
