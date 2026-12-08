# 파일럿: 두 사람이 같은 사진을 따로 칠한 번호 라벨(data_by_user/<이름>/<과일>/instances_fixed)의 일치도를 잰다
"""작성: 2026-11-28
실행: python scripts/pilot_agreement.py <과일> <이름A> <이름B> [--iou 0.5]
사진마다 ① 이진 Dice(열매 전체) ② 열매 개수 차이(%) ③ 열매 짝 맞추기(IoU 기준) F1 과 한쪽만 칠한 열매 수.
과일 중앙값을 찍고, 결과를 pilot_<과일>_<A>_<B>.csv 로 남긴다. 두 사람이 모두 저장한 사진만 센다.
"""
import argparse
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
from core import paths                       # noqa: E402
from domain.maskio import read_u16           # noqa: E402
from api.usercopy import USER_DIR, is_reverted, user_folder   # noqa: E402


SMALL = 0.001   # 사진 넓이의 0.1% 보다 작은 열매 = «작은 열매»(블루베리 평균이 0.38%) — Codex: 작은 열매는 따로 집계


def match(a, b, thr, keep=None):
    """번호 배열 두 장에서 IoU>=thr 인 열매 짝(1:1, 큰 IoU 먼저)을 센다 → (짝 수, A 열매 수, B 열매 수).
    keep 을 주면 그 조건(넓이 화소 수 → True/False)에 맞는 열매만 센다(짝은 한쪽만 맞아도 인정)."""
    ia = [v for v in np.unique(a) if v]; ib = [v for v in np.unique(b) if v]
    if keep:
        aa = dict(zip(*np.unique(a[a > 0], return_counts=True))); bb = dict(zip(*np.unique(b[b > 0], return_counts=True)))
        ia = [v for v in ia if keep(aa[v])]; ib = [v for v in ib if keep(bb[v])]
        a = np.where(np.isin(a, ia), a, 0); b = np.where(np.isin(b, ib), b, 0)
    if not ia or not ib:
        return 0, len(ia), len(ib)
    # 겹치는 쌍만 세려고 (a, b) 번호 조합의 화소 수를 한 번에 센다
    m = (a > 0) | (b > 0)
    pair, cnt = np.unique(np.stack([a[m], b[m]]).T, axis=0, return_counts=True)
    area_a = dict(zip(*np.unique(a[a > 0], return_counts=True)))
    area_b = dict(zip(*np.unique(b[b > 0], return_counts=True)))
    cand = []
    for (x, y), c in zip(pair, cnt):
        if x and y:
            iou = c / (area_a[x] + area_b[y] - c)
            if iou >= thr:
                cand.append((iou, x, y))
    used_a, used_b, n = set(), set(), 0
    for iou, x, y in sorted(cand, reverse=True):
        if x not in used_a and y not in used_b:
            used_a.add(x); used_b.add(y); n += 1
    return n, len(ia), len(ib)


def saved_names(d):
    """261129 E12: 그 사람이 저장해 둔 번호 PNG 이름 — 되돌린 사본(<stem>.reverted_*)·임시 파일은 뺀다."""
    if not os.path.isdir(d):
        return set()
    return {n for n in os.listdir(d) if n.endswith(".png") and not is_reverted(n) and ".tmp" not in n}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fruit"); ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--iou", type=float, default=0.5)
    o = ap.parse_args()
    da = os.path.join(USER_DIR, user_folder(o.a), o.fruit, "instances_fixed")
    db = os.path.join(USER_DIR, user_folder(o.b), o.fruit, "instances_fixed")
    stems = sorted(saved_names(da) & saved_names(db))   # 261129 E12: 되돌린 사본은 건너뛴다
    rows = []
    for n in stems:
        a, b = read_u16(os.path.join(da, n)), read_u16(os.path.join(db, n))
        if a.shape != b.shape:
            print("크기 다름, 건너뜀:", n); continue
        fa, fb = a > 0, b > 0
        dice = 2 * (fa & fb).sum() / max(fa.sum() + fb.sum(), 1)
        k, na, nb = match(a, b, o.iou)
        f1 = 2 * k / max(na + nb, 1)
        cdiff = abs(na - nb) / max(na, nb, 1)
        ks, sa, sb = match(a, b, o.iou, keep=lambda px: px < SMALL * a.size)
        rows.append({"stem": n[:-4], "dice": round(float(dice), 4), "n_a": na, "n_b": nb,
                     "count_diff": round(cdiff, 4), "matched": k, "f1": round(f1, 4),
                     "only_a": na - k, "only_b": nb - k,
                     "small_a": sa, "small_b": sb, "small_f1": round(2 * ks / max(sa + sb, 1), 4) if sa + sb else ""})
    if not rows:
        print("두 사람이 모두 저장한 사진이 없습니다:", da, db); return 1
    out = os.path.join(HERE, "..", "pilot_%s_%s_%s.csv" % (o.fruit, user_folder(o.a), user_folder(o.b)))
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    med = lambda k: float(np.median([r[k] for r in rows if r[k] != ""] or [float("nan")]))
    p10 = lambda k: float(np.percentile([r[k] for r in rows], 10))
    print("%s · 사진 %d장 · 이진 Dice 중앙값 %.3f · 열매 F1(IoU≥%.1f) 중앙값 %.3f · 개수 차이 중앙값 %.1f%%"
          % (o.fruit, len(rows), med("dice"), o.iou, med("f1"), 100 * med("count_diff")))
    print("  열매 F1 하위 10%% %.3f · 작은 열매 F1 중앙값 %.3f (작은 열매가 있는 사진만)" % (p10("f1"), med("small_f1")))
    print("결과:", os.path.abspath(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
