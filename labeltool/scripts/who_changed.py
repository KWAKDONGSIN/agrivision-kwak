# -*- coding: utf-8 -*-
# 한 사람의 저장본(data_by_user/<이름>)과 지금 툴에 저장된 것을 사진마다 비교해 «누가 무엇을 바꿨나» 표를 만든다
"""사용법:  python scripts/who_changed.py peach 박성문
          python scripts/who_changed.py peach 원본     (이름 대신 «원본» = 데이터셋 원래 라벨과 비교)

기준 = data_by_user/<이름>/<과일>/ (그 사람이 저장한 것)
지금 = data/<과일>/ (툴에 마지막으로 저장된 것)
결과 = data_by_user/변경내역_<과일>_기준_<이름>.csv  (읽기만 하고 라벨은 건드리지 않는다)
"""
import csv
import json
import os
import sys

import numpy as np
from PIL import Image

T = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fruit, base = sys.argv[1], sys.argv[2]
B = os.path.join(T, "data_by_user", base, fruit)
D = os.path.join(T, "data", fruit)
if base == "원본":      # 툴이 띄우는 원래 라벨(app/core/paths.py dataset_for 와 같은 규칙) — 저장된 사진만 본다
    R = [r for r in (open(os.path.join(T, "app", "logs", "last_data_root")).read().strip(),
                     "/data/project/2026summer/kds0206/datasets_resized_2mp")
         if os.path.isdir(os.path.join(r, fruit, "images"))][0]
    B = os.path.join(T, "data_by_user", "_원본보기", fruit)
    os.makedirs(B, exist_ok=True)
    for sub, src in (("masks_fixed", os.path.join(R, fruit, "masks")), ("instances_fixed", os.path.join(D, "instances_gt"))):
        if not os.path.lexists(os.path.join(B, sub)):
            os.symlink(src, os.path.join(B, sub))
# 저장 기록(app/logs/worklog.jsonl) — 사진마다 누가 몇 번 저장했나
saves = {}
for line in open(os.path.join(T, "app", "logs", "worklog.jsonl"), encoding="utf-8"):
    try:
        j = json.loads(line)
    except ValueError:
        continue
    if j.get("fruit") == fruit and j.get("action") == "save":
        saves.setdefault(j.get("stem"), []).append(j.get("by") or "")
status = json.load(open(os.path.join(D, "status.json"), encoding="utf-8"))


def count(p):
    return len(np.unique(np.array(Image.open(p)))) - 1 if os.path.exists(p) else ""


rows = []
for fn in sorted(os.listdir(os.path.join(D, "masks_fixed"))):
    stem = fn[:-4]
    if not os.path.exists(os.path.join(B, "masks_fixed", fn)):
        continue
    old = np.array(Image.open(os.path.join(B, "masks_fixed", fn)).convert("L")) > 0
    new = np.array(Image.open(os.path.join(D, "masks_fixed", fn)).convert("L")) > 0
    add, rem = int((new & ~old).sum()), int((old & ~new).sum())
    st = status.get(stem) or {}
    rows.append({"사진": stem, "바뀜": "예" if add or rem else "아니오",
                 "마지막 저장한 사람": st.get("by", ""), "저장 시각": st.get("at", ""),
                 "저장 횟수": len(saves.get(stem, [])),
                 "저장한 사람 전부": " ".join(sorted(set(saves.get(stem, [])))),
                 "더 칠한 넓이(%)": round(100 * add / max(old.sum(), 1), 1),
                 "지운 넓이(%)": round(100 * rem / max(old.sum(), 1), 1),
                 "열매 수(기준)": count(os.path.join(B, "instances_fixed", fn)),
                 "열매 수(지금)": count(os.path.join(D, "instances_fixed", fn))})
out = os.path.join(T, "data_by_user", "변경내역_%s_기준_%s.csv" % (fruit, base))
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
ch = [r for r in rows if r["바뀜"] == "예"]
print("%s 기준 %d장 중 바뀐 사진 %d장 → %s" % (base, len(rows), len(ch), out))
for r in ch[:15]:
    print("  %s  %s %s  더 칠함 %s%% · 지움 %s%% · 열매 %s→%s" % (
        r["사진"], r["마지막 저장한 사람"], r["저장 시각"], r["더 칠한 넓이(%)"], r["지운 넓이(%)"],
        r["열매 수(기준)"], r["열매 수(지금)"]))
