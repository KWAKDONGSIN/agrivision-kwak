# -*- coding: utf-8 -*-
# 사람 판정 화면 두 개(중복 판정 /review/dup · 라벨 의심 /review/label)의 주소와 기록 — 2026-09-28 새로 만듦, 같은 날 Codex 지적 반영, W4 팀 목록 쌍 추가
"""근거 논문 (원문 확인: kds0206/문서/260928_데이터방법_논문원문확인.md)

- /review/dup  = Barz & Denzler 2020 (arXiv:1902.00423) Sec. 3.1·3.2
  시험 사진마다 학습셋 1등 이웃 한 쌍(시험 사진당 한 쌍), 거리 오름차순으로 사람이 4등급 판정.
  «We used a single annotator and stopped the annotation once the class "Different" has been
  assigned to 20 pairs in a row.» → 판정자·과일마다, 거리순 고정 목록 위의 유효 판정에서 Different 20개 연속이면 멈춤.
  판정은 «그 판정자의 첫 미판정 쌍» 만 받는다(순서 밖은 409). 이미 판정한 쌍을 바꾸는 것은 별도 동작(fix).
- /review/dup?set=team = 같은 화면·같은 규칙으로 «팀 목록 쌍»(team_pairs.csv, 같은 데이터셋 안 쌍 — W4 2026-09-28).
  kind="team". 묶음(group) = «과일:목록이름»(예 apple:박성문_공통) 이고 Different 20연속은 판정자·과일·목록마다.
  «시험 사진당 한 쌍» 규칙은 Barz(시험↔학습) 에만 해당 — 팀 목록에는 쓰지 않는다(같은 쌍 이름만 하나로 합침).
  기록은 app/logs/review_team.jsonl(중복 판정 review_dup.jsonl 과 분리).
- /review/label = Lad & Mueller 2023 점수 낮은 순 + Northcutt 2021 Sec. 4 사람 확인.
  «We consider the example validated (an "error") if fewer than three of the workers agree that the data
  point has the given label (agreement threshold = 3 of 5)» → «라벨 맞음» 표가 판정자 과반에 못 미치면 오류
  (모르겠음도 맞음이 아님). 판정자 5명 미만이면 «판정 부족(n/5)» 도 함께 표시.

입력(읽기만): REVIEW_OUT_DIR(기본 260928_데이터정리효과/out)의 barz_pairs.csv · label_quality.csv ·
model_selection.csv(있으면) · pred_masks/<fruit>/<stem>.png. 없으면 화면이 «준비 중» 을 띄운다.
기록(추가만): app/logs/review_dup.jsonl · review_label.jsonl. 한 줄 = 사건 하나.
  judge {id, ver, target, value} · fix {id, ver, target, value, base} · undo {id, ver, cancel}
  - id 는 서버가 붙인다. 되돌리기는 «취소할 사건 id» 를 받아 그 판정자의 가장 최근 유효 사건과 다르면 409.
    같은 취소를 다시 보내면 한 번만 적용된다. 대상의 값 = 그 대상의 취소 안 된 마지막 사건 값(재판정 뒤 되돌리면 직전 값 복원).
  - ver = 재료 CSV 파일 sha1 앞 12자. 진행·연속 수는 지금 버전의 기록만 재생한다.
  - 읽기→검사→기록 전체를 프로세스 간 파일 잠금(fcntl.flock)으로 감싼다.
판정자 이름은 공용 비밀번호 툴이라 서버가 사람을 확인할 수 없다(이름 도용은 막지 못함 — 한계, 도움말·CHANGES.md 에 적음).
"""

from __future__ import annotations
from contextlib import contextmanager
from typing import Any
import csv
try:
    import fcntl
except ImportError:   # 윈도우 PC 로컬 개발: fcntl 이 없다
    fcntl = None
import hashlib
import threading
import io
import json
import os
import re
import uuid

from flask import abort, jsonify, request, send_file, send_from_directory, Response

from core import paths
from core.util import err_json, now_str
from domain import rules
from domain.maskio import bool_to_png_bytes, load_mask_bool

DEFAULT_OUT = "/data/project/2026summer/platform/work/kwak_dongsin/260928_데이터정리효과/out"
DATA_TOP = "/data/project/2026summer"
STOP_RUN = 20                         # Barz & Denzler 2020 Sec. 3.2 «20 pairs in a row»
N_WORKERS = 5                         # Northcutt 2021 Sec. 4 «presented to five workers»
GRADES = ("exact", "near", "similar", "different")      # Exact Duplicate / Near-Duplicate / Very Similar / Different
VERDICTS = ("wrong", "right", "unsure")                 # 라벨 틀림 / 맞음 / 모르겠음
IMG_EXT = (".png", ".jpg", ".jpeg")
FRUIT_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
LIST_RE = re.compile(r"^[^\x00-\x1f/\\:|]{1,60}$")    # 팀 목록 이름(한글 허용, 경로·구분 문자 거절)
PAIR_KINDS = ("dup", "team")                           # 쌍을 Barz 4등급으로 판정하는 kind
CSV_OF = {"dup": "barz_pairs.csv", "team": "team_pairs.csv", "label": "label_quality.csv"}


def out_dir() -> str:
    """판정 재료 폴더 — 모래상자 시험은 REVIEW_OUT_DIR 로 가짜 재료를 가리킨다."""
    return os.environ.get("REVIEW_OUT_DIR", "").strip() or DEFAULT_OUT


def log_path(kind: str) -> str:
    return os.path.join(paths.APP_DIR, "logs", "review_%s.jsonl" % kind)


# ------------------------------------------------------------ 이름·경로 검사
def ok_fruit(f: Any) -> bool:
    return isinstance(f, str) and bool(FRUIT_RE.match(f))


def ok_group(kind: str, g: Any) -> bool:
    """dup·label 은 과일 이름, team 은 «과일:목록이름»."""
    if kind != "team":
        return ok_fruit(g)
    if not isinstance(g, str) or g.count(":") != 1:
        return False
    f, l = g.split(":")
    return ok_fruit(f) and bool(LIST_RE.match(l)) and l == l.strip()


def ok_stem(s: Any) -> bool:
    """사진 이름 — 경로 문자(/ \\ NUL)·점으로 시작·너무 긴 것은 거절(공백·괄호·한글은 허용)."""
    return (isinstance(s, str) and 0 < len(s) <= 200 and not s.startswith(".")
            and not any(c in s for c in "/\\\0") and s == s.strip())


def _under(p: str, root: str) -> bool:
    root = os.path.realpath(root)
    return p == root or p.startswith(root + os.sep)


def safe_path(p: Any, extra_root: str = "") -> Any:
    """CSV 에 적힌 경로를 realpath 로 풀어 허용 루트 안의 그림 파일일 때만 돌려준다.
    허용 = /data/project/2026summer/ 아래에서 경로 조각 하나가 dataset 으로 시작하는 데이터 폴더, 재료 폴더(out), extra_root."""
    if not isinstance(p, str) or not p or "\0" in p or not os.path.isabs(p):
        return None
    rp = os.path.realpath(p)
    if not rp.lower().endswith(IMG_EXT) or not os.path.isfile(rp):
        return None
    if _under(rp, out_dir()) or (extra_root and _under(rp, extra_root)):
        return rp
    top = os.path.realpath(DATA_TOP)
    if _under(rp, top):
        parts = os.path.relpath(rp, top).split(os.sep)[:-1]
        if any(x.lower().startswith("dataset") for x in parts):
            return rp
    return None


def norm_name(v: Any) -> Any:
    """판정자 이름 정규화 — 앞뒤 공백 제거. 빈 이름·너무 긴 이름·«AI…» 이름은 (None, 오류 문장)."""
    by = str(v or "").strip()
    if not by:
        return None, "판정자 이름을 먼저 적어 주세요."
    if len(by) > rules.NAME_MAX:
        return None, "판정자 이름이 너무 깁니다(%d자까지)." % rules.NAME_MAX
    if any(ord(c) < 32 for c in by):
        return None, "판정자 이름에 쓸 수 없는 글자가 있습니다."
    if by.lower().startswith("ai"):
        return None, "«AI» 로 시작하는 이름은 쓸 수 없습니다(사람 판정만 받습니다)."
    return by, None


# ------------------------------------------------------------ 재료 CSV
_csv_cache: dict = {}


def _read_csv(name: str) -> Any:
    """CSV 를 읽어 (행 목록, sha1 앞 12자) 로. 파일이 바뀌면 다시 읽음. 없으면 None."""
    p = os.path.join(out_dir(), name)
    try:
        st = os.stat(p)
    except OSError:
        return None
    sig = (p, st.st_mtime_ns, st.st_size)
    hit = _csv_cache.get(name)
    if hit and hit[0] == sig:
        return hit[1]
    with open(p, "rb") as f:
        raw = f.read()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    val = (rows, hashlib.sha1(raw).hexdigest()[:12])
    _csv_cache[name] = (sig, val)
    return val


def chosen_models() -> dict:
    """model_selection.csv 의 chosen=1 조합(과일 → combo). 없으면 빈 dict."""
    got = _read_csv("model_selection.csv")
    if not got:
        return {}
    return {r.get("fruit", "").strip(): r.get("combo", "").strip() for r in got[0]
            if str(r.get("chosen", "")).strip() == "1"}


def _model_filter(rows: list) -> list:
    """과일마다 model_selection 의 모델 하나만 남긴다(그 과일 줄이 하나도 안 남으면 거르지 않음)."""
    ch = chosen_models()
    if not ch:
        return rows
    keep = []
    by_fruit: dict = {}
    for r in rows:
        by_fruit.setdefault(r.get("fruit", ""), []).append(r)
    for f, rs in by_fruit.items():
        c = ch.get(f)
        if c:
            sel = [r for r in rs if r.get("model_run", "") == c or r.get("model_run", "").startswith(c + "_")]
            keep.extend(sel or rs)
        else:
            keep.extend(rs)
    return keep


def _num(v: Any, default: float) -> float:
    try:
        x = float(v)
        return x if x == x else default          # NaN 은 맨 뒤로
    except (TypeError, ValueError):
        return default


INF = float("inf")


def _js(x: float) -> Any:
    """JSON 에 못 넣는 무한대(빈 칸·NaN 을 맨 뒤로 보내려고 쓴 값)는 None 으로."""
    return None if x == INF else x


def dup_pairs() -> Any:
    """(과일별 쌍 목록(거리 오름차순), 버전). 시험 사진당 한 쌍 — Barz 는 시험 사진마다 1등 이웃 하나.
    여러 모델 줄이 있으면 model_selection 의 모델로 고정, 그래도 한 시험 사진에 여러 줄이면 거리 최소 한 줄."""
    got = _read_csv("barz_pairs.csv")
    if got is None:
        return None
    rows, ver = got
    by: dict = {}
    for r in _model_filter(rows):
        f, t, tr = r.get("fruit", ""), r.get("test_stem", ""), r.get("train_stem", "")
        if not ok_fruit(f) or not ok_stem(t) or not ok_stem(tr):
            continue
        d = _num(r.get("distance"), INF)
        cur = by.setdefault(f, {}).get(t)
        if cur is None or d < cur["_d"]:
            by[f][t] = {"key": t + "|" + tr, "test_stem": t, "train_stem": tr, "_d": d, "distance": _js(d),
                        "rotation": r.get("rotation", ""), "model_run": r.get("model_run", ""),
                        "test_image_path": r.get("test_image_path", ""),
                        "train_image_path": r.get("train_image_path", ""),
                        "n_rows": (cur or {}).get("n_rows", 0) + 1}
        else:
            cur["n_rows"] += 1
    return {f: sorted(d.values(), key=lambda p: (p["_d"], p["key"])) for f, d in by.items()}, ver


def team_pairs() -> Any:
    """(묶음 «과일:목록» 별 쌍 목록(거리 오름차순), 버전). 팀이 뽑은 같은 데이터셋 안 쌍이라 «시험 사진당 한 쌍» 은 안 쓴다.
    같은 (a, b) 쌍 줄이 여럿이면 거리 최소 한 줄(n_rows 표시)."""
    got = _read_csv(CSV_OF["team"])
    if got is None:
        return None
    rows, ver = got
    by: dict = {}
    for r in rows:
        f, l = r.get("fruit", "").strip(), r.get("list_name", "").strip()
        a, b = r.get("a_stem", ""), r.get("b_stem", "")
        g = f + ":" + l
        if not ok_group("team", g) or not ok_stem(a) or not ok_stem(b):
            continue
        d = _num(r.get("distance"), INF)
        k = a + "|" + b
        cur = by.setdefault(g, {}).get(k)
        if cur is None or d < cur["_d"]:
            it = {k2: r.get(k2, "") for k2 in ("proposed_drop", "embed_cos", "ak_n_match", "frame_gap", "team_verdict",
                                               "a_image_path", "b_image_path")}
            it.update(key=k, fruit=f, list_name=l, a_stem=a, b_stem=b, _d=d, distance=_js(d),
                      n_rows=(cur or {}).get("n_rows", 0) + 1)
            by[g][k] = it
        else:
            cur["n_rows"] += 1
    return {g: sorted(d.values(), key=lambda p: (p["_d"], p["key"])) for g, d in by.items()}, ver


def label_items() -> Any:
    """(과일별 사진 목록(score 오름차순), 버전). 한 사진에 줄이 여럿이면 (모델 고정 뒤) 가장 낮은 점수 줄."""
    got = _read_csv("label_quality.csv")
    if got is None:
        return None
    rows, ver = got
    by: dict = {}
    for r in _model_filter(rows):
        f, s = r.get("fruit", ""), r.get("stem", "")
        if not ok_fruit(f) or not ok_stem(s):
            continue
        sc = _num(r.get("score"), INF)
        cur = by.setdefault(f, {}).get(s)
        if cur is None or sc < cur["_s"]:
            it = {k: r.get(k, "") for k in ("rotation", "model_run", "mean_px_score", "fg_dice_pred_vs_label",
                                            "n_fg_label", "n_fg_pred", "image_path", "mask_path")}
            it.update(stem=s, _s=sc, score=_js(sc), n_rows=(cur or {}).get("n_rows", 0) + 1)
            by[f][s] = it
        else:
            cur["n_rows"] += 1
    return {f: sorted(d.values(), key=lambda it: (it["_s"], it["stem"])) for f, d in by.items()}, ver


# ------------------------------------------------------------ 기록(사건) 재생
_LOCAL_LOCK = threading.RLock()


@contextmanager
def log_lock(kind: str, exclusive: bool):
    """프로세스 간 파일 잠금 — 읽기→검사→기록 전체를 감싼다(여러 서버 워커가 떠도 한 줄씩)."""
    p = log_path(kind) + ".lock"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if fcntl is None:
        # shortcut: 윈도우는 한 프로세스 안 잠금뿐이다(공유 잠금도 배타로), 윈도우에서 서버 여러 개를 띄우면 msvcrt 잠금으로 바꿀 것
        with _LOCAL_LOCK:
            yield
        return
    with open(p, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def replay(kind: str, fruit: str, ver: str) -> dict:
    """지금 버전·과일의 기록을 처음부터 재생 → 판정자마다 {events, cancelled, value, ev, last, rids}.
    value[대상] = 그 대상의 취소 안 된 마지막 사건 값, last = 취소 안 된 가장 최근 사건."""
    out: dict = {}
    p = log_path(kind)
    if not os.path.exists(p):
        return out
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("fruit") != fruit or r.get("ver") != ver:
                continue
            J = out.setdefault(r.get("by", ""), {"events": [], "cancelled": set(), "rids": set()})
            if r.get("rid"):
                J["rids"].add(r["rid"])
            a = r.get("action")
            if a in ("judge", "fix"):
                J["events"].append(r)
            elif a == "undo":
                valid = [e for e in J["events"] if e["id"] not in J["cancelled"]]
                if valid and valid[-1]["id"] == r.get("cancel"):      # 쓸 때 검사했지만 재생도 같은 규칙
                    J["cancelled"].add(r["cancel"])
    for J in out.values():
        valid = [e for e in J["events"] if e["id"] not in J["cancelled"]]
        J["value"], J["ev"] = {}, {}
        for e in valid:
            J["value"][e["target"]] = e["value"]
            J["ev"][e["target"]] = e["id"]
        J["last"] = valid[-1] if valid else None
    return out


def _empty() -> dict:
    return {"events": [], "cancelled": set(), "rids": set(), "value": {}, "ev": {}, "last": None}


def run_different(pairs: list, value: dict) -> int:
    """거리순 고정 목록 위에서, 앞에서부터 이어진 유효 판정들의 끝쪽 Different 연속 수."""
    n = 0
    for p in pairs:
        v = value.get(p["key"])
        if v is None:
            break
        n = n + 1 if v == "different" else 0
    return n


def _append(kind: str, row: dict) -> None:
    p = log_path(kind)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def _last_pub(J: dict) -> Any:
    e = J["last"]
    return None if e is None else {"id": e["id"], "action": e["action"], "target": e["target"], "value": e["value"]}


def tally(seqs: dict) -> dict:
    """Northcutt 2021 — «라벨 맞음» 표가 판정자 과반에 못 미치면 오류(맞음×2 ≤ 판정자 수, 5명이면 맞음 3 미만).
    판정자 5명 미만이면 short(판정 부족)."""
    t: dict = {}
    for J in seqs.values():
        for stem, v in J["value"].items():
            c = t.setdefault(stem, {"n": 0, "wrong": 0, "right": 0, "unsure": 0})
            c["n"] += 1
            c[v] = c.get(v, 0) + 1
    for c in t.values():
        c["error"] = c["right"] * 2 <= c["n"]
        c["short"] = c["n"] < N_WORKERS
        c["need"] = N_WORKERS
    return t


# ------------------------------------------------------------ 주소
def register(app: Any, ctx: Any) -> None:
    """판정 화면 두 개와 그 API 를 붙인다."""
    page_dir = os.path.join(paths.APP_DIR, "static", "review")

    @app.route("/review/dup")
    def review_dup_page():
        return send_from_directory(page_dir, "dup.html")

    @app.route("/review/label")
    def review_label_page():
        return send_from_directory(page_dir, "label.html")

    def targets(kind: str) -> Any:
        return {"dup": dup_pairs, "team": team_pairs, "label": label_items}[kind]()

    PAIR_FIELDS = {"dup": ("key", "test_stem", "train_stem", "distance", "rotation", "model_run", "n_rows"),
                   "team": ("key", "fruit", "list_name", "a_stem", "b_stem", "distance", "proposed_drop", "embed_cos",
                            "ak_n_match", "frame_gap", "team_verdict", "n_rows")}

    def state(kind: str, fruit: str, by: str, seqs: Any = None, got: Any = None) -> Any:
        got = got or targets(kind)
        if got is None:
            return {"ok": True, "ready": False, "kind": kind, "source": os.path.join(out_dir(), CSV_OF[kind])}
        allt, ver = got
        fruits = [{"fruit": f, "n": len(v)} for f, v in sorted(allt.items())]
        lst = allt.get(fruit, []) if ok_group(kind, fruit) else []
        if seqs is None:
            with log_lock(kind, False):
                seqs = replay(kind, fruit, ver) if lst else {}
        J = seqs.get(by) or _empty()
        base = {"ok": True, "ready": True, "kind": kind, "ver": ver, "fruits": fruits, "fruit": fruit if lst else "", "by": by,
                "mine": dict(J["value"]), "mine_ev": dict(J["ev"]), "last_event": _last_pub(J),
                "judges": {k: len(v["value"]) for k, v in seqs.items() if v["value"]}}
        if kind in PAIR_KINDS:
            run = run_different(lst, J["value"])
            nxt = next((p["key"] for p in lst if p["key"] not in J["value"]), None)
            base.update(pairs=[{k: p[k] for k in PAIR_FIELDS[kind]} for p in lst],
                        run_different=run, stopped=run >= STOP_RUN, stop_run=STOP_RUN,
                        next_key=None if run >= STOP_RUN else nxt)
        else:
            pdir = os.path.join(out_dir(), "pred_masks", fruit)
            base.update(items=[{k: it[k] for k in ("stem", "score", "mean_px_score", "fg_dice_pred_vs_label",
                                                   "n_fg_label", "n_fg_pred", "rotation", "model_run", "n_rows")}
                               | {"has_pred": os.path.isfile(os.path.join(pdir, it["stem"] + ".png"))} for it in lst],
                        tally=tally(seqs), need=N_WORKERS)
        return base

    def api_state(kind: str) -> Any:
        by, bad = norm_name(request.args.get("by", ""))
        if bad and request.args.get("by", "").strip():
            return err_json(bad, 400)
        return jsonify(state(kind, request.args.get("fruit", ""), by or ""))

    def write(kind: str, action: str) -> Any:
        """judge · fix · undo 공통. 잠금 안에서 재생→검사→추가→상태."""
        d = request.get_json(force=True, silent=True) or {}
        by, bad = norm_name(d.get("by"))
        if bad:
            return err_json(bad, 400)
        fruit = d.get("fruit", "")
        rid = str(d.get("rid") or "")[:64]
        got = targets(kind)
        if got is None:
            return err_json("판정 재료가 아직 없습니다.", 409)
        allt, ver = got
        lst = allt.get(fruit, []) if ok_group(kind, fruit) else []
        if not lst:
            return err_json("없는 과일입니다.", 404)
        if d.get("ver") != ver:
            return err_json("판정 재료가 바뀌었습니다(버전 %s). 화면을 새로 불러옵니다." % ver, 409)
        allowed = GRADES if kind in PAIR_KINDS else VERDICTS
        keyname = "key" if kind in PAIR_KINDS else "stem"
        with log_lock(kind, True):
            seqs = replay(kind, fruit, ver)
            J = seqs.get(by) or _empty()
            if rid and rid in J["rids"]:                     # 같은 요청 재전송 — 한 번만 적용
                return jsonify(state(kind, fruit, by, seqs, got) | {"repeat": True})
            row = {"id": uuid.uuid4().hex[:12], "at": now_str(), "action": action, "fruit": fruit, "ver": ver,
                   "by": by}
            if rid:
                row["rid"] = rid
            if action == "undo":
                cancel = d.get("cancel")
                if cancel and cancel in J["cancelled"]:
                    return jsonify(state(kind, fruit, by, seqs, got) | {"repeat": True})
                if J["last"] is None:
                    return err_json("되돌릴 판정이 없습니다.", 409)
                if cancel != J["last"]["id"]:
                    return err_json("다른 창에서 판정이 바뀌어 되돌릴 대상이 다릅니다. 화면을 새로 불러옵니다.", 409)
                row.update(cancel=cancel, target=J["last"]["target"])
            else:
                target, value = d.get(keyname, ""), d.get("value", "")
                if value not in allowed:
                    return err_json("판정 값은 %s 중 하나입니다." % "·".join(allowed), 400)
                item = next((x for x in lst if x[keyname] == target), None)
                if item is None:
                    return err_json("없는 대상입니다(과일·이름 확인).", 404)
                if action == "judge":
                    if target in J["value"]:
                        return err_json("이미 판정한 대상입니다(바꾸려면 «내 판정 고치기»).", 409)
                    if kind in PAIR_KINDS:
                        if run_different(lst, J["value"]) >= STOP_RUN:
                            return err_json("Different 가 %d개 연속이라 이 과일 판정은 멈췄습니다(Barz & Denzler 2020). "
                                            "잘못 누른 것이면 «되돌리기» 를 쓰세요." % STOP_RUN, 409)
                        nxt = next((p["key"] for p in lst if p["key"] not in J["value"]), None)
                        if target != nxt:
                            return err_json("거리순 다음 쌍이 아닙니다(다른 창에서 진행됨). 화면을 새로 불러옵니다.", 409)
                else:                                          # fix — 이미 판정한 대상만, 화면이 본 사건 id 와 같아야
                    if target not in J["value"]:
                        return err_json("아직 판정하지 않은 대상은 고칠 수 없습니다.", 409)
                    if d.get("base") != J["ev"][target]:
                        return err_json("다른 창에서 이 판정이 바뀌었습니다. 화면을 새로 불러옵니다.", 409)
                    if J["value"][target] == value:
                        return jsonify(state(kind, fruit, by, seqs, got) | {"repeat": True})
                    row["base"] = d.get("base")
                row.update(target=target, value=value)
                if kind == "dup":
                    row.update(test_stem=item["test_stem"], train_stem=item["train_stem"], distance=item["distance"])
                elif kind == "team":
                    row.update(list_name=item["list_name"], a_stem=item["a_stem"], b_stem=item["b_stem"],
                               distance=item["distance"])
            _append(kind, row)
            seqs = replay(kind, fruit, ver)
            return jsonify(state(kind, fruit, by, seqs, got) | {"event": row["id"]})

    # W1 중복 판정 · W2 라벨 의심 · W4 팀 목록 쌍 — 같은 모양의 주소
    for kind in ("dup", "team", "label"):
        app.add_url_rule("/api/review/%s/state" % kind, "api_review_%s_state" % kind, (lambda k=kind: api_state(k)))
        for act in ("judge", "fix", "undo"):
            app.add_url_rule("/api/review/%s/%s" % (kind, act), "api_review_%s_%s" % (kind, act),
                             (lambda k=kind, a=act: write(k, a)), methods=["POST"])

    SIDES = {"dup": ("test", "train"), "team": ("a", "b")}

    def pair_img(kind: str) -> Any:
        side = request.args.get("side", "")
        got = targets(kind)
        fruit = request.args.get("fruit", "")
        pair = next((p for p in ((got[0] if got else {}).get(fruit, []) if ok_group(kind, fruit) else [])
                     if p["key"] == request.args.get("key", "")), None)
        if pair is None or side not in SIDES[kind]:
            abort(404)
        p = safe_path(pair[side + "_image_path"])          # CSV 경로도 허용 루트 안 그림 파일만
        if not p:
            abort(404)
        return send_file(p, max_age=3600)

    def summary_csv(kind: str) -> Any:
        """판정 집계 CSV — 묶음(과일·목록)마다 등급별 판정 수(판정자마다 한 표), 판정자 수, 멈춘 판정자.
        교수님께 «무슨 기준으로 몇 개» 를 보이는 용도. 지금 버전(ver) 기록만 센다."""
        got = targets(kind)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["kind", "fruit", "list_name", "n_pairs", "n_pairs_judged", "exact", "near", "similar", "different",
                    "n_judges", "n_judges_stopped", "stopped_by", "stopped", "ver", "rule"])
        if got is not None:
            allt, ver = got
            for g, lst in sorted(allt.items()):
                with log_lock(kind, False):
                    seqs = replay(kind, g, ver)
                c = {x: 0 for x in GRADES}
                judged, judges, stopped = set(), [], []
                for by, J in sorted(seqs.items()):
                    if not J["value"]:
                        continue
                    judges.append(by)
                    for t, v in J["value"].items():
                        c[v] = c.get(v, 0) + 1
                        judged.add(t)
                    if run_different(lst, J["value"]) >= STOP_RUN:
                        stopped.append(by)
                f, l = (g.split(":", 1) if kind == "team" else (g, "Barz_시험↔학습"))
                w.writerow([kind, f, l, len(lst), len(judged), c["exact"], c["near"], c["similar"], c["different"],
                            len(judges), len(stopped), ";".join(stopped), int(bool(stopped)), ver,
                            "Barz&Denzler2020 4등급·거리 오름차순·판정자별 Different %d연속 멈춤" % STOP_RUN])
        name = "review_%s_summary.csv" % kind
        return Response("\ufeff" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=%s" % name})

    for kind in PAIR_KINDS:
        app.add_url_rule("/api/review/%s/img" % kind, "api_review_%s_img" % kind, (lambda k=kind: pair_img(k)))
        app.add_url_rule("/api/review/%s/summary.csv" % kind, "api_review_%s_summary" % kind,
                         (lambda k=kind: summary_csv(k)))

    @app.route("/api/review/label/file")
    def api_review_label_file():
        """which=image(사진) · label(라벨 마스크) · pred(예측 마스크). 마스크는 0/255 PNG 로 바꿔 보낸다
        (16비트 번호 마스크는 브라우저가 8비트로 줄이며 작은 번호를 0 으로 만들기 때문)."""
        fruit, stem, which = request.args.get("fruit", ""), request.args.get("stem", ""), request.args.get("which", "")
        if not ok_fruit(fruit) or not ok_stem(stem):
            abort(404)
        got = label_items()
        it = next((x for x in (got[0] if got else {}).get(fruit, []) if x["stem"] == stem), None)
        if it is None:
            abort(404)
        if which == "image":
            p = safe_path(it["image_path"])
        elif which == "label":
            p = safe_path(it["mask_path"])
        elif which == "pred":
            pdir = os.path.join(out_dir(), "pred_masks", fruit)
            p = safe_path(os.path.join(pdir, stem + ".png"))
            if p and not _under(p, pdir):
                p = None
        else:
            abort(404)
        if not p:
            abort(404)
        if which == "image":
            return send_file(p, max_age=3600)
        return Response(bool_to_png_bytes(load_mask_bool(p)), mimetype="image/png")
