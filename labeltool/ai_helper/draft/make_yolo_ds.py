# -*- coding: utf-8 -*-
# 모델 초벌 학습용 YOLO 분할 데이터셋을 만든다 — 툴이 지금 보여 주는 번호 라벨(사람 수정 > 팀 초벌 > 원본)을 다각형으로
"""작성: 2026-09-23
실행(kwak 환경, 툴과 같은 원본 폴더): LABELTOOL_DATA_ROOT=$(cat ../../app/logs/last_data_root) python make_yolo_ds.py
결과: ../yolo_ds/{images,labels}/{train,val}/<fruit>__<stem>.* (사진은 심볼릭 링크 — 원본 안 건드림), data.yaml
클래스: 0 apple · 1 blueberry · 2 grape · 3 peach. 사람이 «뺀» 사진(confirmed exclude)은 넣지 않는다.
"""
import os, sys, random, json
import cv2, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "app"))
from core.paths import img_path, stems_of                     # noqa: E402
from api.instances import load_inst, mask_path_of              # noqa: E402
from domain.maskio import load_mask_bool                       # noqa: E402
from scipy import ndimage                                      # noqa: E402
from core.status_store import read_status                      # noqa: E402

FR = ["apple", "blueberry", "grape", "peach"]
OUT = os.path.join(HERE, "..", os.environ.get("DS_NAME", "yolo_ds"))
# V2=1: 포도·복숭아는 원본 정답 번호(포도 CERTH instances_seed · 복숭아 instances_gt + 검수에서 더한 큰 덩어리)
V2 = os.environ.get("V2") == "1"
from core.paths import DATA_DIR                                # noqa: E402
random.seed(0)
n_img = n_obj = 0
lost_small = lost_frag = 0   # 261128: YOLO 다각형으로 바꾸며 잃는 것(정본 번호 마스크와 다른 점)을 센다
# 261128: 사진마다 라벨 출처와 «사람이 확정한 정답인가» 를 남긴다 → make_session_split 이 검증에 사람 정답만 쓴다
src_rows = ["key,fruit,stem,kind,human"]
for sp in ("train", "val"):
    for k in ("images", "labels"):
        os.makedirs(os.path.join(OUT, k, sp), exist_ok=True)
ONLY = sys.argv[1:] or FR
for ci, f in enumerate(FR):
    if f not in ONLY:
        continue
    st = read_status(f)
    for stem in stems_of(f):
        conf = (st.get(stem) or {}).get("confirmed") or {}   # 261128: 아래 윤곽 변수 c 와 이름이 겹치지 않게(Codex 검토)
        if conf.get("status") == "exclude":
            continue                         # 사람이 뺀 사진. 툴은 열매 0개 저장을 막고 «제외» 로 받는다(빈 사진도 여기서 빠진다)
        if conf.get("status") == "flag":
            continue                         # 261128: 사람이 애매로 남긴 사진은 풀릴 때까지 넣지 않는다(규칙 R2·R10)
        arr, kind, _ = load_inst(f, stem)
        v2_replaced = False                  # 261129: V2 가 라벨을 원본 정답으로 바꿨는가
        if V2 and f in ("grape", "peach"):
            gp = os.path.join(DATA_DIR, f, "instances_seed" if f == "grape" else "instances_gt", stem + ".png")
            mp = mask_path_of(f, stem)
            if os.path.exists(gp) and os.path.exists(mp):
                from PIL import Image
                g = np.array(Image.open(gp)).astype(np.int32); m = load_mask_bool(mp)
                g[~m] = 0
                left, n = ndimage.label(m & (g == 0))
                if n:
                    sz = ndimage.sum(np.ones_like(left), left, range(1, n + 1))
                    nxt = int(g.max())
                    for k in np.nonzero(sz >= 300)[0]:
                        nxt += 1; g[left == k + 1] = nxt
                arr = g; v2_replaced = True
        if arr is None:                      # 번호가 없는 과일(포도 원본): 칠한 덩어리마다 한 열매(툴의 cc4 와 같다)
            mp = mask_path_of(f, stem)
            if not os.path.exists(mp):
                continue
            arr = ndimage.label(load_mask_bool(mp), structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])[0]
        H, W = arr.shape
        lines = []
        for v in np.unique(arr):
            if v == 0:
                continue
            cs, _ = cv2.findContours((arr == v).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            big = [c for c in cs if cv2.contourArea(c) >= 12]
            if not big:
                lost_small += 1; continue                         # 너무 작은 열매는 빠진다
            lost_frag += len(cs) > 1                            # 조각난 열매는 가장 큰 조각만 남는다
            cs = big
            c = max(cs, key=cv2.contourArea).reshape(-1, 2)      # 가려져 조각난 열매는 가장 큰 조각
            if len(c) < 3:
                continue
            lines.append("%d " % ci + " ".join("%.5f %.5f" % (x / W, y / H) for x, y in c))
        if not lines:
            continue
        sp = "val" if random.random() < 0.1 else "train"
        # 사람 정답 = 사람이 번호를 고친 것(fixed) 또는 사람이 «원본 그대로 맞음/고침» 으로 확정한 원본 번호(gt)
        # 261129: 번호 라벨의 사람 확정은 confirmed_instances 에 남는다(번호 저장, instances.py). 마스크 확정(confirmed)만 보면
        # 번호를 고쳐 확정한 사진이 빠지고, 마스크만 «맞음» 인 원본 번호(오류 목록 있음)가 들어갈 수 있다. V2 로 라벨을 바꾼 사진은 사람 정답 아님.
        inst_st = ((st.get(stem) or {}).get("confirmed_instances") or {}).get("status")   # ci 는 위에서 클래스 번호라 다른 이름
        human = int(kind in ("fixed", "gt") and inst_st in ("ok", "fixed") and not v2_replaced)
        src_rows.append("%s__%s,%s,%s,%s,%d" % (f, stem, f, stem, kind or "cc4", human))
        src = img_path(f, stem)
        name = "%s__%s" % (f, stem)
        dst = os.path.join(OUT, "images", sp, name + os.path.splitext(src)[1])
        if not os.path.lexists(dst):
            os.symlink(src, dst)
        with open(os.path.join(OUT, "labels", sp, name + ".txt"), "w") as fo:
            fo.write("\n".join(lines) + "\n")
        n_img += 1; n_obj += len(lines)
    print(f, "done", n_img, n_obj, flush=True)
with open(os.path.join(OUT, "data.yaml"), "w") as fo:
    fo.write("path: %s\ntrain: images/train\nval: images/val\nnames: {0: apple, 1: blueberry, 2: grape, 3: peach}\n" % os.path.abspath(OUT))
with open(os.path.join(OUT, "sources.csv"), "w", encoding="utf-8") as fo:
    fo.write(chr(10).join(src_rows) + chr(10))
print("합계 사진 %d · 열매 %d · 사람 정답 %d" % (n_img, n_obj, sum(r.endswith(",1") for r in src_rows[1:])))
print("변환 손실: 너무 작아 빠진 열매 %d · 조각 중 가장 큰 것만 남은 열매 %d (정본은 번호 마스크 PNG)" % (lost_small, lost_frag))
