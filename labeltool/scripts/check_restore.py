# 되돌린 팀 라벨(data/<과일>/masks_fixed·instances_fixed)이 사진 원본과 이름·크기가 맞는지 대조한다 — 서버 재배포 4단계
"""작성: 2026-11-28
실행: LABELTOOL_DATA_ROOT=<사진 원본 폴더> python scripts/check_restore.py
맞지 않는 것이 하나라도 있으면 목록을 찍고 exit 1. 장수만 세면 이름·크기가 달라 라벨이 안 붙는 것을 놓친다.
"""
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
from core.paths import DATA_DIR, FRUITS, img_path      # noqa: E402

bad, ok = [], 0
for f in FRUITS:
    for sub in ("masks_fixed", "instances_fixed"):
        d = os.path.join(DATA_DIR, f, sub)
        if not os.path.isdir(d):
            continue
        for n in sorted(os.listdir(d)):
            if not n.endswith(".png"):
                continue
            stem = n[:-4]
            ip = img_path(f, stem)
            if not os.path.exists(ip):
                bad.append("%s/%s/%s: 사진 없음 (%s)" % (f, sub, stem, ip)); continue
            with Image.open(ip) as a, Image.open(os.path.join(d, n)) as b:
                if a.size != b.size:
                    bad.append("%s/%s/%s: 크기 다름 사진 %s · 라벨 %s" % (f, sub, stem, a.size, b.size)); continue
            ok += 1
print("맞음 %d · 안 맞음 %d" % (ok, len(bad)))
for b in bad[:50]:
    print("  " + b)
sys.exit(1 if bad else 0)
