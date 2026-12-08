# -*- coding: utf-8 -*-
# 저장이 성공하면 저장한 사람 이름 폴더(data_by_user/<이름>/<과일>/)에 같은 파일을 한 벌 더 남긴다
"""이름별 저장 사본 — 2026-10-02

사진 한 장에 저장 자리가 하나라, 다른 사람이 같은 사진을 다시 저장하면 앞 사람 것이 덮인다
(복숭아: 박성문 = 개수용 · 곽동신·최인훈 = 세그멘테이션용). 그래서 저장이 **성공한 뒤** 그 요청이
쓴 파일만 `data_by_user/<이름>/<과일>/{masks_fixed,instances_fixed,boxes}/` 에 복사한다.

261128: 예전에는 응답이 나간 뒤(after_request) 공용 파일을 복사해서, 그 사이 다른 사람이 같은 사진을
저장하면 뒷사람 결과가 앞사람 이름으로 남을 수 있었다. 이제 각 저장 함수가 **저장 잠금 안에서**
keep() 을 부른다.

- 기존 저장·화면·내보내기는 바꾸지 않는다(`data/` 는 예전 그대로).
- 복사가 실패해도 저장 응답은 그대로 나간다(로그만 남긴다).
"""

from __future__ import annotations
from typing import Any
import os
import re
import shutil
import threading
import time

from core import paths
from core.util import log_exc
from domain import rules

USER_DIR = os.path.join(paths.ROOT, "data_by_user")
EXT = {"masks_fixed": ".png", "instances_fixed": ".png", "boxes": ".json"}
REVERTED_TAG = ".reverted_"      # 261129 E12: 되돌린 사본은 <stem>.reverted_<시각>.<확장자> 로 이름을 바꿔 둔다


def user_folder(by: Any) -> str:
    """이름을 폴더 이름으로 — 앞뒤 공백을 떼고 경로 글자는 _ 로 바꾼다."""
    name = re.sub(r'[\\/\x00-\x1f]', "_", str(by or "").strip()[:rules.NAME_MAX]).lstrip(".")
    return name or "이름없음"


def copy_for(by: Any, fruit: str, stem: str, subs: Any) -> list[str]:
    """`data/<과일>/<sub>/<stem>` 을 이름 폴더로 복사하고, 복사한 경로 목록을 돌려준다."""
    out = []
    for sub in subs:
        src = os.path.join(paths.DATA_DIR, fruit, sub, stem + EXT[sub])
        if not os.path.exists(src):
            continue
        dst = os.path.join(USER_DIR, user_folder(by), fruit, sub, stem + EXT[sub])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".tmp%d.%d" % (os.getpid(), threading.get_ident())   # 261129: 같은 사진을 두 저장이 동시에 복사하면 PID 만으로는 임시 이름이 겹친다(boxes.py 와 같게)
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        out.append(dst)
    return out


def keep(by: Any, fruit: str, stem: str, subs: Any) -> None:
    """저장 함수가 **자기 저장 잠금 안에서** 부른다. 실패해도 저장은 그대로 둔다(로그만)."""
    try:
        if fruit in paths.FRUITS and stem and not rules.name_missing(by):
            copy_for(by, fruit, stem, subs)
    except Exception:
        log_exc("이름별 저장 사본을 만들지 못했습니다(저장 자체는 됐습니다)")


def is_reverted(name: str) -> bool:
    """261129 E12: 파일 이름이 «되돌린 사본» 인가(pilot_agreement.py 가 건너뛴다)."""
    return REVERTED_TAG in os.path.basename(str(name))


def mark_reverted(by: Any, fruit: str, stem: str, subs: Any) -> list[str]:
    """261129 E12: 되돌리기가 성공하면 그 사람의 이름별 사본을 지우지 않고 «되돌림» 이름으로 바꾼다.
    저장 잠금 안에서 부른다. 실패해도 되돌리기는 그대로 둔다(로그만). 바꾼 경로 목록을 돌려준다."""
    out = []
    try:
        if fruit not in paths.FRUITS or not stem or rules.name_missing(by):
            return out
        ts = time.strftime("%Y%m%d_%H%M%S")
        for sub in subs:
            src = os.path.join(USER_DIR, user_folder(by), fruit, sub, stem + EXT[sub])
            if not os.path.exists(src):
                continue
            dst, n = os.path.join(os.path.dirname(src), stem + REVERTED_TAG + ts + EXT[sub]), 1
            while os.path.exists(dst):          # 같은 초에 두 번 되돌리면 _2, _3 …
                n += 1
                dst = os.path.join(os.path.dirname(src), "%s%s%s_%d%s" % (stem, REVERTED_TAG, ts, n, EXT[sub]))
            os.replace(src, dst)
            out.append(dst)
    except Exception:
        log_exc("이름별 사본에 «되돌림» 표시를 못 했습니다(되돌리기 자체는 됐습니다)")
    return out


def register(app: Any, ctx: Any) -> None:
    """예전 after_request 복사는 없앴다(위 261128 설명). server.py 의 등록 목록은 그대로 두려고 남긴다."""
    return None
