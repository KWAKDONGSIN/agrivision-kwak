# 이름 없는(없음·빈칸·«익명»·문자열 아님) 변경 요청을 모든 변경 API 가 400 으로 막고 파일을 안 바꾸는지 본다
# -*- coding: utf-8 -*-
"""t7 — 서버 이름 강제(260929 Codex 지적1 · 코드 C01). 작성: 2026-09-29

무엇을 못박나 (`app/domain/rules.py name_missing` · `app/api/*.py`)
  변경 API 11곳이 by 가 없음·"  "·"익명"·123 이면 400 «이름을 적어야 저장됩니다» 를 주고,
  모래상자 `data/<과일>/` 의 json·png 와 worklog·내보내기 폴더가 **한 바이트도 안 바뀐다.**
  대조: 이름을 넣은 /api/save 는 200.
모래상자 포트는 5451 고정(w1 레인 규칙).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import sandbox as L                                   # tests/lib/sandbox.py

FR = "peach"
PORT = 5451
BAD = [("없음", None), ("빈칸", "  "), ("익명", "익명"), ("숫자", 123)]
MSG = "이름을 적어야 저장됩니다."


def snapshot():
    data = L.md5_tree(os.path.join(L.SB, "data", FR), exts=(".json", ".png", ".jsonl"))
    wl = os.path.join(L.SB, "app", "logs", "worklog.jsonl")
    exp = os.path.join(L.SB, "exports")
    return (data, L.md5(wl) if os.path.exists(wl) else None,
            sorted(os.listdir(exp)) if os.path.isdir(exp) else [])


def main():
    L.sync()
    L.reset_status()
    L.clear_exports()
    p = L.start(port=PORT)
    try:
        a = L.Api(base="http://127.0.0.1:%d" % PORT)
        stem = a.get("/api/list?fruit=%s&page_size=500" % FR)["items"][0]["stem"]
        calls = [
            ("/api/save", {"fruit": FR, "stem": stem, "action": "exclude"}),
            ("/api/revert", {"fruit": FR, "stem": stem}),
            ("/api/status", {"fruit": FR, "stem": stem, "status": "ok", "confirm": True}),
            ("/api/save_instances", {"fruit": FR, "stem": stem, "counts": {}}),
            ("/api/revert_instances", {"fruit": FR, "stem": stem}),
            ("/api/boxes", {"fruit": FR, "stem": stem, "boxes": []}),
            ("/api/worklog", {"fruit": FR, "stem": stem, "action": "save"}),
            ("/api/apply_duplicate_exclusions", {"fruit": FR}),
            ("/api/exclude_group", {"fruit": FR, "stem": stem}),
            ("/api/undo_exclude_group", {"fruit": FR, "stems": [stem]}),
            ("/api/export_start", {"fruit": FR, "kinds": ["mask"]}),
        ]
        before = snapshot()
        for path, body in calls:
            for tag, by in BAD:
                b = dict(body)
                if by is not None:
                    b["by"] = by
                code, r = a.post(path, b)
                L.chk("t7 %s by=%s → 400 이름 필요" % (path, tag),
                      code == 400 and (r or {}).get("error") == MSG, (code, r))
        L.chk("t7 막힌 요청 뒤 data·worklog·내보내기 폴더가 그대로", snapshot() == before)
        code, r = a.post("/api/save", {"fruit": FR, "stem": stem, "action": "flag", "by": "t7", "note": "t7"})
        L.chk("t7 대조: 이름을 넣으면 /api/save 200", code == 200, (code, r))
    finally:
        L.stop(p)
    return L.summary("t7_name_required")


if __name__ == "__main__":
    sys.exit(main())
