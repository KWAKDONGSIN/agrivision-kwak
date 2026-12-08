# 라벨링 비용 실험: 사진 묶음마다 조건(none·sam·yolo·yolo+sam)을 고정 seed 로 무작위 배정해 조건표 한 장을 쓴다
"""작성: 2026-11-29 (261129 E11)
실행: python scripts/assign_conditions.py --fruit apple [--fruit peach …] [--groups 묶음.csv] [--seed 3407] [--out 경로] [--force]

- 묶음: --groups 를 주면 그 CSV(열 fruit,stem,group)를 쓴다. 안 주면 그 과일의 모든 사진을
  닮은 사진 묶음(data/<과일>/duplicates.json)끼리 한 묶음으로, 나머지는 한 장 = 한 묶음으로 본다
  (닮은 사진이 서로 다른 조건에 갈라지지 않게).
- 배정: 과일마다 묶음 이름을 정렬 → seed 로 섞기 → 조건 네 개를 차례로 돌려 준다(조건별 묶음 수가 1 이하로 차이 남).
- 결과: app/config/conditions.json (paths.CONDITIONS_FILE). 이미 있으면 --force 없이는 덮어쓰지 않는다
  (--force 면 옛 파일을 <이름>.bak_<시각> 으로 남기고 쓴다). 툴은 이 파일을 읽기만 한다.
- 261202 s7: --review-mode full|suspect_only 면 모든 사진의 검토 방식을 그것으로(표의 "review_mode"),
  --review-mode split 이면 조건마다 묶음을 seed 로 섞어 full·suspect_only 를 번갈아 준다(표의 "review_modes").
  주지 않으면 예전과 똑같은 표다(검토 방식 칸 없음).
"""
import argparse
import csv
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))
from core import paths                        # noqa: E402
from core.conditions import CONDITIONS, REVIEW_MODES        # noqa: E402


def groups_from_csv(p, fruits):
    """CSV(fruit,stem,group) → {과일: {stem: 묶음}}."""
    out = {f: {} for f in fruits}
    with open(p, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            fr, st, g = (r.get("fruit") or "").strip(), (r.get("stem") or "").strip(), (r.get("group") or "").strip()
            if fr in out and st and g:
                out[fr][st] = g
    return out


def groups_default(fruit):
    """그 과일의 모든 사진 → 닮은 사진 묶음은 dup<번호>, 나머지는 stem 그대로."""
    of = {}
    dp = os.path.join(paths.DATA_DIR, fruit, "duplicates.json")
    if os.path.exists(dp):
        with open(dp, encoding="utf-8") as f:
            for i, g in enumerate(json.load(f).get("groups") or []):
                for st in g:
                    of[st] = "dup%d" % i
    return {st: of.get(st, st) for st in paths.stems_of(fruit)}


def assign(photo_group, seed):
    """{과일: {stem: 묶음}} → {과일: {묶음: 조건}} — 같은 입력·seed 면 늘 같은 결과."""
    rng = random.Random(seed)
    out = {}
    for fruit in sorted(photo_group):
        names = sorted(set(photo_group[fruit].values()))
        rng.shuffle(names)
        out[fruit] = {g: CONDITIONS[i % len(CONDITIONS)] for i, g in enumerate(names)}
    return out


def assign_review(groups, seed):
    """261202 s7: {과일: {묶음: 조건}} → {과일: {묶음: 검토 방식}} — 조건마다 따로 섞어 번갈아 준다(조건과 엇갈리게)."""
    rng = random.Random(seed + 1)
    out = {}
    for fruit in sorted(groups):
        out[fruit] = {}
        for cond in CONDITIONS:
            names = sorted(g for g, c in groups[fruit].items() if c == cond)
            rng.shuffle(names)
            for i, g in enumerate(names):
                out[fruit][g] = REVIEW_MODES[i % len(REVIEW_MODES)]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fruit", action="append", required=True, choices=paths.FRUITS)
    ap.add_argument("--groups", help="CSV(fruit,stem,group) — 없으면 닮은 사진 묶음 기준")
    ap.add_argument("--seed", type=int, default=3407)
    ap.add_argument("--out", default=paths.CONDITIONS_FILE)
    ap.add_argument("--force", action="store_true", help="이미 있는 조건표를 바꾼다(옛 파일은 .bak_ 로 남김)")
    ap.add_argument("--review-mode", choices=list(REVIEW_MODES) + ["split"],
                    help="261202: 검토 방식(full·suspect_only 전부 같게, split = 조건마다 반반)")
    o = ap.parse_args(argv)
    fruits = sorted(set(o.fruit))
    pg = groups_from_csv(o.groups, fruits) if o.groups else {f: groups_default(f) for f in fruits}
    if os.path.exists(o.out):
        if not o.force:
            print("조건표가 이미 있습니다(덮어쓰지 않음):", os.path.abspath(o.out), "— 바꾸려면 --force")
            return 1
        os.replace(o.out, o.out + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
    data = {"made_at": time.strftime("%Y-%m-%d %H:%M:%S"), "seed": o.seed, "conditions": list(CONDITIONS),
            "groups": assign(pg, o.seed), "photo_group": pg}
    if o.review_mode in REVIEW_MODES:
        data["review_mode"] = o.review_mode
    elif o.review_mode == "split":
        data["review_modes"] = assign_review(data["groups"], o.seed)
    os.makedirs(os.path.dirname(os.path.abspath(o.out)), exist_ok=True)
    tmp = o.out + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, o.out)
    for fruit in fruits:
        n = {c: 0 for c in CONDITIONS}
        for c in data["groups"][fruit].values():
            n[c] += 1
        print("%s · 사진 %d장 · 묶음 %d개 · %s" % (fruit, len(pg[fruit]), len(data["groups"][fruit]),
                                             " · ".join("%s %d" % kv for kv in n.items())))
    print("조건표:", os.path.abspath(o.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
