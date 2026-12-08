# /api/canon 이 정본 manifest 에서 빠진 사진 이름만 주고, manifest 가 없으면 예전처럼 끄는지 검증한다(0929 U03).
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from PIL import Image

T = Path(__file__).resolve().parents[2]
REAL = Path('/data/project/2026summer/kds0206/datasets_merged_260924/manifest.csv')   # 읽기만
D = Path(tempfile.mkdtemp(prefix='canon_', dir=T/'tests/_sandbox'))
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__'))
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    p = D/'fixture'/fruit/'images'
    p.mkdir(parents=True)
    for s in ('a1', 'a2', 'a3'):
        Image.new('RGB', (8, 8)).save(p/(s + '.png'))
man = D/'manifest.csv'
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
os.environ['LABELTOOL_CANON_MANIFEST'] = str(man)
sys.path.insert(0, str(D/'app'))
import server
from api import photos
c = server.app.test_client()
n = 0
# ① manifest 가 없으면 끔
j = c.get('/api/canon?fruit=peach').get_json()
assert j == {'available': False, 'excluded': [], 'included': []}, j
n += 1
# ② excluded_* 만 · 툴에 없는 이름은 뺌 · 사유·AI 칸은 응답에 없음 · 줄 없는 과일은 끔
man.write_text('﻿fruit,stem,action,reason,source\n'
               'peach,a1,keep,,human\npeach,a2,excluded_duplicate,reviewed_duplicate,ai\n'
               'peach,zz,excluded_flag,x,ai\npeach,a3,needs_human,,ai\ngrape,a1,excluded_cih_dup,,ai\n', encoding='utf-8')
j = c.get('/api/canon?fruit=peach').get_json()
assert j['available'] and j['excluded'] == ['a2'] and j['included'] == ['a1', 'a3'] and set(j) == {'available', 'excluded', 'included', 'manifest'}, j
assert 'reviewed_duplicate' not in c.get('/api/canon?fruit=peach').get_data(as_text=True)
assert c.get('/api/canon?fruit=grape').get_json()['excluded'] == ['a1']
assert c.get('/api/canon?fruit=grape').get_json()['included'] == []   # C06: manifest 에 없는 a2·a3 는 포함 아님(확인 불가)
assert c.get('/api/canon?fruit=apple').get_json()['available'] is False
assert c.get('/api/canon?fruit=nope').status_code == 400
n += 1
# ③ 파일이 바뀌면 다시 읽음 · 칸이 모자라면 끔
time.sleep(0.02)
man.write_text('fruit,stem\npeach,a1\n', encoding='utf-8')
os.utime(man, (time.time() + 5, time.time() + 5))
assert c.get('/api/canon?fruit=peach').get_json()['available'] is False
# ③-2 C06: 부분 manifest(a1 한 줄) = a2·a3 는 포함도 제외도 아님 · action/stem 빈 줄·잘린 줄이 있으면 끔
def put(txt):
    man.write_text(txt, encoding='utf-8'); t = time.time() + 10 + put.k; put.k += 1; os.utime(man, (t, t))
put.k = 0
put('fruit,stem,action\npeach,a1,keep\n')
j = c.get('/api/canon?fruit=peach').get_json()
assert j['available'] and j['excluded'] == [] and j['included'] == ['a1'], j
for bad in ('peach,a1,keep\npeach,a2,\n', 'peach,a1,keep\npeach,a2\n', 'peach,a1,keep\npeach,,keep\n', 'peach,a1,keep\n,a2,keep\n'):
    put('fruit,stem,action\n' + bad)
    assert c.get('/api/canon?fruit=peach').get_json()['available'] is False, bad
    assert c.get('/api/canon?fruit=grape').get_json()['available'] is False, bad
n += 1
# ④ 진짜 정본 manifest(읽기만): 사과 제외 572 · 정본 429 (1,001장 중) — 툴 사진 목록 없이 함수로만 센다
if REAL.exists():
    photos.CANON_MANIFEST = str(REAL)
    photos._canon_cache.clear()
    ex, listed = photos.canon_excluded('apple')
    rows = sum(1 for ln in REAL.read_text(encoding='utf-8').splitlines()[1:] if ln.startswith('apple,'))
    assert len(ex) == 572 and rows - len(ex) == 429 and len(listed - ex) == 429, (len(ex), rows)
    # C06: 기본 manifest 는 빈 칸 줄 0 → 네 과일 정본 숫자 그대로
    got = {f: len(photos.canon_excluded(f)[1] - photos.canon_excluded(f)[0]) for f in ('apple', 'blueberry', 'grape', 'peach')}
    assert got == {'apple': 429, 'blueberry': 1112, 'grape': 2300, 'peach': 123}, got
    n += 1
print(f'통과 {n} / 실패 0')
