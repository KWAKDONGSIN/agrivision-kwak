# -*- coding: utf-8 -*-
# 같은 사진을 두 사람이 열었을 때 나중 사람에게 «○○가 편집 중» 을 알려 주는 곳(T04, 2026-09-28)
"""그림판이 사진을 열어 두는 동안 20초마다 «나 이 사진 보고 있음» 을 보낸다(POST /api/presence).

- 서버 **메모리에만** 둔다(파일·status.json 을 안 건드림). 서버를 다시 켜면 비지만 20초 안에 다시 찬다.
- 창마다 cid(그림판이 만든 임의 글자)로 구분한다 — 같은 이름으로 창 두 개를 열어도 따로 센다.
- 알림만 한다. 저장은 막지 않는다(나중에 저장한 쪽이 남는 것은 전과 같다).
- 답의 others = 이 사진을 **나보다 먼저** 열어 둔 다른 창들. 먼저 연 사람에게는 알리지 않는다.
- TTL 안에 소식이 없으면 나간 것으로 본다(창을 닫았거나 다른 사진으로 갔거나 네트워크가 끊김).
  크롬은 뒤에 숨은 탭의 타이머를 1분에 한 번까지 늦추므로 TTL 은 그보다 넉넉히 둔다.
"""

from __future__ import annotations
from typing import Any
import threading
import time

from flask import jsonify, request

from core.paths import check
from core.util import err_json
from domain import rules

TTL_S = 150            # 이만큼 소식이 없으면 나간 것으로 본다
MAX_CLIENTS = 2000     # 창 수 상한(이상한 요청이 메모리를 채우지 못하게) — 넘으면 가장 오래 조용한 창부터 버린다

_guard = threading.Lock()
_by_cid: dict[str, dict] = {}     # cid → {"key": (과일, 사진), "who": 이름, "since": 연 시각, "last": 마지막 소식}


def _prune(now: float) -> None:
    for c in [c for c, v in _by_cid.items() if now - v["last"] > TTL_S]:
        del _by_cid[c]
    if len(_by_cid) > MAX_CLIENTS:
        for c, _ in sorted(_by_cid.items(), key=lambda kv: kv[1]["last"])[:len(_by_cid) - MAX_CLIENTS]:
            del _by_cid[c]


def register(app: Any, ctx: Any) -> None:
    """라우트 1개를 붙인다."""

    @app.route("/api/presence", methods=["POST"])
    def api_presence():
        # 창을 닫을 때는 navigator.sendBeacon 으로 오므로 Content-Type 을 믿지 않는다
        d = request.get_json(force=True, silent=True) or {}
        cid = str(d.get("cid") or "")[:64]
        if not cid:
            return err_json("cid 가 없습니다.", 400)
        now = time.time()
        if d.get("leave"):                             # 사진을 닫음·창을 닫음
            with _guard:
                _by_cid.pop(cid, None)
            return jsonify({"ok": True, "others": []})
        fruit, stem = d.get("fruit", ""), d.get("stem", "")
        check(fruit, stem)
        who = str(d.get("who") or "").strip()[:rules.NAME_MAX]
        key = (fruit, stem)
        with _guard:
            _prune(now)
            me = _by_cid.get(cid)
            if not me or me["key"] != key:             # 처음 왔거나 다른 사진으로 옮김 → 이 사진은 지금부터
                me = _by_cid[cid] = {"key": key, "since": now}
            me["who"], me["last"] = who, now
            others = [{"who": v["who"], "open_s": round(now - v["since"]), "idle_s": round(now - v["last"])}
                      for c, v in _by_cid.items()
                      if c != cid and v["key"] == key and v["since"] < me["since"]]
        others.sort(key=lambda o: -o["open_s"])
        return jsonify({"ok": True, "others": others, "ttl_s": TTL_S})
