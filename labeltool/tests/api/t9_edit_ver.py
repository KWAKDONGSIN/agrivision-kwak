"""t9 — 같은 사진을 두 사람이 고칠 때 «나중 사람이 말없이 덮어쓰기» 막기(261202 s0-a). 작성: 2026-12-02

무엇을 못박나
  1. /api/item 이 그 사진의 «버전»(edit_ver)을 준다.
  2. 저장 요청에 열 때 받은 버전(base_ver)을 같이 보내면 —
     · 그 사이 아무도 안 저장했으면 200 + 새 버전(edit_ver)
     · 그 사이 다른 사람이 저장했으면 409 + «다른 사람이 먼저 저장했습니다…» 이고 파일은 그대로.
  3. 버전을 안 보내는 예전 화면의 요청은 지금처럼 저장된다(기본 동작 그대로).
  대상 주소: /api/save(fixed) · /api/save_instances · /api/boxes · /api/revert · /api/revert_instances
모래상자 포트는 빈 포트를 스스로 찾는다.
"""
import base64
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import sandbox as L                                   # tests/lib/sandbox.py

import numpy as np
from PIL import Image

FR = "peach"
MSG = "다른 사람이 먼저 저장했습니다"


def png_uri(arr_u8_rgba):
    b = io.BytesIO()
    Image.fromarray(arr_u8_rgba).save(b, format="PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def files_md5(stem):
    out = []
    for sub, ext in (("masks_fixed", ".png"), ("instances_fixed", ".png"), ("boxes", ".json")):
        p = os.path.join(L.SB, "data", FR, sub, stem + ext)
        out.append(L.md5(p) if os.path.exists(p) else None)
    return out


def main():
    L.sync()
    L.reset_status()
    port = L.free_port(5461)
    p = L.start(port=port)
    try:
        a = L.Api(base="http://127.0.0.1:%d" % port)
        stem = a.get("/api/list?fruit=%s&page_size=500" % FR)["items"][1]["stem"]
        q = "fruit=%s&stem=%s" % (FR, stem)
        c, raw = a.get_bytes("/mask?%s&layer=gt" % q)
        m = np.array(Image.open(io.BytesIO(raw)).convert("L")) > 0
        H, W = m.shape
        rgba = np.zeros((H, W, 4), np.uint8); rgba[..., 3] = 255
        rgba[m, 0] = rgba[m, 1] = rgba[m, 2] = 255
        mask_uri = png_uri(rgba)
        inst = np.zeros((H, W, 4), np.uint8); inst[..., 3] = 255; inst[m, 0] = 1
        inst_uri = png_uri(inst)

        it = a.get("/api/item?" + q)
        v0 = it.get("edit_ver")
        L.chk("t9 ① /api/item 이 edit_ver 를 준다", isinstance(v0, str) and len(v0) > 0, it.get("edit_ver"))

        # 사람 A 가 열어 둔 버전 v0 으로 저장 → 200 + 새 버전
        code, r = a.post("/api/save", {"fruit": FR, "stem": stem, "action": "fixed", "png": mask_uri,
                                       "by": "t9A", "base_ver": v0})
        v1 = (r or {}).get("edit_ver")
        L.chk("t9 ② 버전이 맞으면 마스크 저장 200 + 새 버전", code == 200 and v1 and v1 != v0, (code, r and {k: r.get(k) for k in ("ok", "edit_ver", "error")}))
        L.chk("t9 ② /api/item 도 같은 새 버전", a.get("/api/item?" + q).get("edit_ver") == v1)

        # 사람 B 는 v0 때 열었다 → 이제 저장하면 409, 파일 그대로
        before = files_md5(stem)
        for path, body in [
            ("/api/save", {"action": "fixed", "png": mask_uri}),
            ("/api/save_instances", {"png": inst_uri, "counts": {}}),
            ("/api/boxes", {"boxes": [{"xyxy": [5, 5, 40, 40], "cls": "fruit"}]}),
            ("/api/revert", {}),
            ("/api/revert_instances", {}),
        ]:
            b = dict(body, fruit=FR, stem=stem, by="t9B", base_ver=v0)
            code, r = a.post(path, b)
            L.chk("t9 ③ 낡은 버전 %s → 409 «%s»" % (path, MSG),
                  code == 409 and MSG in str((r or {}).get("error", "")) and (r or {}).get("ok") is False,
                  (code, r))
        L.chk("t9 ③ 거절된 뒤 마스크·번호·상자 파일이 그대로", files_md5(stem) == before, (before, files_md5(stem)))

        # 사슬 저장(그림판처럼): 받은 새 버전으로 이어서 번호 → 상자
        code, r = a.post("/api/save_instances", {"fruit": FR, "stem": stem, "png": inst_uri, "counts": {},
                                                 "by": "t9A", "base_ver": v1})
        v2 = (r or {}).get("edit_ver")
        L.chk("t9 ④ 새 버전으로 번호 저장 200 + 또 새 버전", code == 200 and v2 and v2 != v1, (code, r and r.get("error")))
        code, r = a.post("/api/boxes", {"fruit": FR, "stem": stem, "by": "t9A", "base_ver": v2,
                                        "boxes": [{"xyxy": [5, 5, 40, 40], "cls": "fruit"}]})
        v3 = (r or {}).get("edit_ver")
        L.chk("t9 ④ 이어서 상자 저장 200 + 또 새 버전", code == 200 and v3 and v3 != v2, (code, r and r.get("error")))

        # 예전 화면(버전 안 보냄) → 지금처럼 저장된다
        code, r = a.post("/api/boxes", {"fruit": FR, "stem": stem, "by": "t9old",
                                        "boxes": [{"xyxy": [6, 6, 30, 30], "cls": "fruit"}]})
        L.chk("t9 ⑤ 버전 없는 예전 요청은 그대로 저장 200", code == 200 and (r or {}).get("ok"), (code, r))
        code, r = a.post("/api/save", {"fruit": FR, "stem": stem, "action": "fixed", "png": mask_uri, "by": "t9old"})
        L.chk("t9 ⑤ 버전 없는 마스크 저장도 200", code == 200 and (r or {}).get("ok"), (code, r and r.get("error")))
        code, r = a.post("/api/save", {"fruit": FR, "stem": stem, "action": "fixed", "png": mask_uri,
                                       "by": "t9old", "base_ver": ""})
        L.chk("t9 ⑤ 빈 버전('')도 예전처럼 200", code == 200, (code, r and r.get("error")))
        # 판정만 바꾸는 요청(ok/flag/exclude)은 버전을 보지 않는다(그림을 안 쓴다) — 보내도 막지 않는다
        code, r = a.post("/api/save", {"fruit": FR, "stem": stem, "action": "flag", "by": "t9A", "base_ver": "낡음"})
        L.chk("t9 ⑥ 판정만(flag) 은 버전과 무관하게 200", code == 200, (code, r and r.get("error")))
    finally:
        L.stop(p)
    return L.summary("t9_edit_ver")


if __name__ == "__main__":
    sys.exit(main())
