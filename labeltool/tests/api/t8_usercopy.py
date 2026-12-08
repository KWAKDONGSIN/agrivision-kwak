# -*- coding: utf-8 -*-
# 이름별 저장 사본(app/api/usercopy.py) 시험 — 모래상자 서버에서 실제로 저장해 보고 이름 폴더를 확인한다
import base64
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import sandbox as S

SB = os.path.join(S.SB_ROOT, "usercopy")
S.sync(SB)
import shutil
shutil.rmtree(os.path.join(SB, "data_by_user"), ignore_errors=True)   # 앞 시험이 남긴 것
p = S.start(S.PORT, SB)
try:
    a = S.Api()
    fruit, stem = "peach", "210629-t4-20"
    U = os.path.join(SB, "data_by_user")
    D = os.path.join(SB, "data", fruit)
    S.chk("시작 전 이름 폴더 없음", not os.path.exists(U))

    code, png = a.get_bytes("/instances?fruit=%s&stem=%s" % (fruit, stem))
    S.chk("번호 마스크 읽기 200", code == 200, str(code))
    uri = "data:image/png;base64," + base64.b64encode(png).decode()

    # ① 번호 저장 → 곽동신 폴더에 번호·마스크 두 파일, 공용 저장과 바이트 동일
    c, r = a.post("/api/save_instances", {"fruit": fruit, "stem": stem, "by": " 시험동신 ", "png": uri})
    S.chk("번호 저장 200", c == 200 and r.get("ok"), str(r)[:200])
    for sub in ("instances_fixed", "masks_fixed"):
        mine = os.path.join(U, "시험동신", fruit, sub, stem + ".png")
        S.chk("① %s 사본 생김" % sub, os.path.exists(mine))
        S.chk("① %s 공용과 동일" % sub, os.path.exists(mine) and
              S.sha256(mine) == S.sha256(os.path.join(D, sub, stem + ".png")))
    S.chk("① 상자는 아직 안 복사", not os.path.exists(os.path.join(U, "시험동신", fruit, "boxes")))

    # ② 상자 저장 → boxes 사본
    c, r = a.post("/api/boxes", {"fruit": fruit, "stem": stem, "by": "시험동신",
                                 "boxes": [{"id": 1, "cls": "fruit", "xyxy": [10, 10, 60, 60], "src": "human"}]})
    S.chk("상자 저장 200", c == 200 and r.get("ok"), str(r)[:200])
    mine = os.path.join(U, "시험동신", fruit, "boxes", stem + ".json")
    S.chk("② 상자 사본 생김·동일", os.path.exists(mine) and
          S.sha256(mine) == S.sha256(os.path.join(D, "boxes", stem + ".json")))

    # ③ 다른 사람이 같은 사진을 저장해도 앞 사람 사본은 그대로
    before = S.sha256(os.path.join(U, "시험동신", fruit, "boxes", stem + ".json"))
    c, r = a.post("/api/boxes", {"fruit": fruit, "stem": stem, "by": "시험인훈",
                                 "boxes": [{"id": 1, "cls": "fruit", "xyxy": [20, 20, 50, 50], "src": "human"}]})
    S.chk("③ 다른 사람 저장 200", c == 200)
    S.chk("③ 시험인훈 폴더 생김", os.path.exists(os.path.join(U, "시험인훈", fruit, "boxes", stem + ".json")))
    S.chk("③ 시험동신 사본 안 바뀜", S.sha256(os.path.join(U, "시험동신", fruit, "boxes", stem + ".json")) == before)

    # ④ 실패한 저장(이름 없음 400)·파일을 안 쓰는 저장(ok)은 복사하지 않는다
    c, r = a.post("/api/boxes", {"fruit": fruit, "stem": stem, "by": "", "boxes": []})
    S.chk("④ 이름 없으면 400", c == 400)
    c, r = a.post("/api/save", {"fruit": fruit, "stem": stem, "by": "시험확인만", "action": "ok"})
    S.chk("④ ok 저장 200", c == 200)
    S.chk("④ ok 는 폴더 안 만듦", not os.path.exists(os.path.join(U, "시험확인만")))

    # ⑤ 이름에 경로 글자가 있어도 data_by_user 밖으로 못 나간다
    c, r = a.post("/api/boxes", {"fruit": fruit, "stem": stem, "by": "../../밖",
                                 "boxes": [{"id": 1, "cls": "fruit", "xyxy": [1, 1, 21, 21], "src": "human"}]})
    S.chk("⑤ 저장 200", c == 200)
    S.chk("⑤ 폴더가 안에 생김", os.path.isdir(os.path.join(U, "_.._밖")), str(os.listdir(U)))
    S.chk("⑤ 모래상자 밖에 안 생김", not os.path.exists(os.path.join(os.path.dirname(SB), "밖")))
finally:
    S.stop(p)
sys.exit(S.summary("t8_usercopy"))
