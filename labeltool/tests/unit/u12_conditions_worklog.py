# 261129 E11: 작업 기록(worklog)에 draft_version·condition 이 남는지, 조건표 배정 스크립트가 seed 로 같은 결과를 내는지,
# 조건표가 없으면 unassigned(예전 동작)인지, /draft 가 초벌 폴더 이름을 알리는지, 그림판이 그 값을 보내는지 본다.
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from PIL import Image

T = Path(__file__).resolve().parents[2]
(T/'tests/_sandbox').mkdir(parents=True, exist_ok=True)
D = Path(tempfile.mkdtemp(prefix='cond_', dir=T/'tests/_sandbox'))
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__', 'config', '_backup_*'))
STEMS = ['a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7', 'a8']
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    p = D/'fixture'/fruit/'images'
    p.mkdir(parents=True)
    for s in STEMS:
        Image.new('RGB', (32, 32)).save(p/(s + '.png'))
COND = D/'app'/'config'/'conditions.json'
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
os.environ['LABELTOOL_CONDITIONS'] = str(COND)
sys.path.insert(0, str(D/'app'))
import server   # noqa: E402

P_OK, P_BAD = [0], []


def chk(name, cond, info=''):
    if cond:
        P_OK[0] += 1
    else:
        P_BAD.append(name); print('실패:', name, info)


c = server.app.test_client()
wl = D/'app'/'logs'/'worklog.jsonl'
last = lambda: json.loads(wl.read_text(encoding='utf-8').splitlines()[-1])
base = {'fruit': 'peach', 'stem': 'a1', 'action': 'save', 'by': '조건시험'}

# ① 조건표가 없으면 unassigned · draft_version 없으면 none · 이상한 값도 none
chk('표 없음 → 파일 없음', not COND.exists())
r = c.post('/api/worklog', json=base)
chk('표 없음 → 기록 200', r.status_code == 200, r.data[:200])
row = last()
chk('표 없음 → condition unassigned', row.get('condition') == 'unassigned', row)
chk('draft_version 없음 → none', row.get('draft_version') == 'none', row)
chk('작업자 이름 by 그대로', row.get('by') == '조건시험', row)
c.post('/api/worklog', json={**base, 'draft_version': 'draft_v3'}); chk('draft_v3 그대로 남음', last()['draft_version'] == 'draft_v3', last())
c.post('/api/worklog', json={**base, 'draft_version': 'draft_v2+draft_color'}); chk('여러 초벌 + 로 남음', last()['draft_version'] == 'draft_v2+draft_color')
for bad in ('../etc', 'X' * 80, 5, None, ''):
    c.post('/api/worklog', json={**base, 'draft_version': bad}); chk('이상한 draft_version %r → none' % (bad,), last()['draft_version'] == 'none', last())
c.post('/api/worklog', json={**base, 'action': 'exclude'}); chk('빼기 줄에도 condition', last().get('condition') == 'unassigned')
it = c.get('/api/item?fruit=peach&stem=a1')
chk('표 없음 → /api/item condition unassigned', it.status_code == 200 and it.get_json().get('condition') == 'unassigned', it.data[:200])

# ② 배정 스크립트 — 묶음 CSV(두 장씩 한 묶음) · 같은 seed = 같은 결과 · 조건별 묶음 수 고르게 · 있으면 안 덮어씀
gcsv = D/'groups.csv'
with open(gcsv, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(['fruit', 'stem', 'group'])
    for i, s in enumerate(STEMS):
        w.writerow(['peach', s, 'g%d' % (i // 2)])
SCRIPT = T/'scripts'/'assign_conditions.py'
env = {**os.environ}


def run(*a):
    return subprocess.run([sys.executable, str(SCRIPT), *a], capture_output=True, text=True, env=env, cwd=str(D))


alt = D/'alt.json'
r1 = run('--fruit', 'peach', '--groups', str(gcsv), '--seed', '7', '--out', str(COND))
chk('스크립트 rc 0', r1.returncode == 0, r1.stdout + r1.stderr)
r2 = run('--fruit', 'peach', '--groups', str(gcsv), '--seed', '7', '--out', str(alt))
a, b = json.loads(COND.read_text(encoding='utf-8')), json.loads(alt.read_text(encoding='utf-8'))
chk('같은 seed → 같은 배정', a['groups'] == b['groups'], (a['groups'], b['groups']))
chk('seed 가 파일에 남음', a['seed'] == 7)
vals = list(a['groups']['peach'].values())
chk('묶음 4개 · 조건 넷이 하나씩', sorted(vals) == sorted(['none', 'sam', 'yolo', 'yolo+sam']), vals)
r3 = run('--fruit', 'peach', '--groups', str(gcsv), '--seed', '8', '--out', str(COND))
chk('있으면 --force 없이 안 덮어씀', r3.returncode == 1 and json.loads(COND.read_text(encoding='utf-8'))['seed'] == 7, r3.stdout)
r4 = run('--fruit', 'peach', '--groups', str(gcsv), '--seed', '8', '--out', str(alt), '--force')
chk('--force 면 옛 파일을 .bak_ 로 남김', r4.returncode == 0 and any(p.name.startswith('alt.json.bak_') for p in D.iterdir()), r4.stdout + r4.stderr)

# ③ 조건표가 생기면 기록·/api/item 이 표를 따른다(같은 묶음 = 같은 조건)
want = a['groups']['peach'][a['photo_group']['peach']['a3']]
c.post('/api/worklog', json={**base, 'stem': 'a3'}); chk('표 있음 → 기록 condition = 표', last()['condition'] == want, (last(), want))
c.post('/api/worklog', json={**base, 'stem': 'a4'}); chk('같은 묶음(a3·a4) = 같은 조건', last()['condition'] == want)
chk('표 있음 → /api/item condition', c.get('/api/item?fruit=peach&stem=a3').get_json().get('condition') == want)
c.post('/api/worklog', json={**base, 'fruit': 'grape', 'stem': 'a1'}); chk('표에 없는 과일 → unassigned', last()['condition'] == 'unassigned')
COND.write_text('망가진 json', encoding='utf-8')
c.post('/api/worklog', json=base); chk('깨진 표 → unassigned(저장은 됨)', last()['condition'] == 'unassigned')

# ④ /draft 가 어느 초벌 폴더를 줬는지 머리글로 알린다
dd = D/'data'/'peach'/'draft_v2'; dd.mkdir(parents=True)
Image.new('I;16', (32, 32)).save(dd/'a1.png')
r = c.get('/draft?fruit=peach&stem=a1')
chk('/draft X-Draft-Version = draft_v2', r.status_code == 200 and r.headers.get('X-Draft-Version') == 'draft_v2', (r.status_code, dict(r.headers)))

# ⑤ 그림판 — 기록에 draft_version 을 보내고, 조건 none 이면 초벌을 막고, 초벌 폴더 이름을 모은다
js = (T/'app'/'static'/'paint'/'paint.js').read_text(encoding='utf-8')
chk('그림판: 기록 몸통에 draft_version', 'draft_version: S.draftVer || "none"' in js)
chk('그림판: X-Draft-Version 을 읽는다', 'X-Draft-Version' in js and 'noteDraft(meta.draft' in js)
chk('그림판: 조건 none 이면 모델 초벌을 막는다', js.count('if (noDraft()) return say(') == 1 and 'noDraft()) return say(' in js.split('async function splitBy')[1][:400])
chk('그림판: 조건은 item.condition === "none" 일 때만', 'S.item.condition === "none"' in js)
print(f'통과 {P_OK[0]} / 실패 {len(P_BAD)}')
sys.exit(1 if P_BAD else 0)
