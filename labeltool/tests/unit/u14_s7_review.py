# 261202 s7 «지금 할 수 있는 것» 시험 — 작성: 2026-12-02
#  ① retrain.sh: 문법 · dry-run 기본(처음부터·lr0 0.0005·AdamW·patience 15·날짜/seed 이름) · FROM 이어 학습 · 아무 파일도 안 만듦
#  ② predict.py: 초벌 PNG 옆에 <stem>.conf.json(열매별 신뢰도) — 가짜 ultralytics 로(GPU 안 씀), PNG 형식 그대로
#  ③ /draft?kind=conf: 초벌 없음 404 · 신뢰도 없음 404 «신뢰도 정보 없음» · 있음 200(초벌과 같은 폴더)
#  ④ worklog review_mode(full 기본 · suspect_only · 이상한 값 → full) · 조건표 review_mode / review_modes → /api/item · review_mode_assigned
#  ⑤ assign_conditions --review-mode (full · split) — 예전 표(옵션 없음)에는 칸이 안 생김
#  ⑥ 그림판: 단추·기준 칸·작업 기록 몸통 · 옛 동작(조건 칸) 그대로
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import numpy as np
from PIL import Image

T = Path(__file__).resolve().parents[2]
(T/'tests/_sandbox').mkdir(parents=True, exist_ok=True)
D = Path(tempfile.mkdtemp(prefix='s7_', dir=T/'tests/_sandbox'))
P_OK, P_BAD = [0], []


def chk(name, cond, info=''):
    if cond:
        P_OK[0] += 1
    else:
        P_BAD.append(name); print('실패:', name, info)


# ── ① retrain.sh ──────────────────────────────────────────────────────
RT = T/'ai_helper'/'draft'/'retrain.sh'
chk('retrain.sh 문법(bash -n)', subprocess.run(['bash', '-n', str(RT)]).returncode == 0)
before = sorted(os.listdir(T/'ai_helper')) + sorted(os.listdir(T/'ai_helper'/'draft'))
env = dict(os.environ, DRY_RUN='1', LABELTOOL_DATA_ROOT='/없는/폴더')
env.pop('GPUS', None); env.pop('TAG', None); env.pop('FROM', None); env.pop('SEED', None)
r = subprocess.run(['bash', str(RT)], env=env, capture_output=True, text=True, timeout=60)
out = r.stdout
chk('dry-run 기본 rc 0', r.returncode == 0, r.stderr[-300:])
tr = [l for l in out.splitlines() if 'name=retrain_' in l]
chk('기본 = 기본 가중치에서 처음부터(model=yolo11m-seg.pt)', tr and 'model=yolo11m-seg.pt' in tr[0], tr)
chk('기본 lr0=0.0005 · optimizer=AdamW', tr and 'lr0=0.0005' in tr[0] and 'optimizer=AdamW' in tr[0], tr)
chk('patience 기본값 15 그대로', tr and 'patience=15' in tr[0], tr)
import datetime
day = datetime.date.today().strftime('%y%m%d')
chk('결과 이름에 날짜·seed(retrain_<YYMMDD>_s0)', tr and ('name=retrain_%s_s0' % day) in tr[0], tr)
env2 = dict(env, FROM='runs/old/weights/best.pt', SEED='3', TAG='newlabels', LR0='0.001', PATIENCE='30')
r2 = subprocess.run(['bash', str(RT)], env=env2, capture_output=True, text=True, timeout=60)
tr2 = [l for l in r2.stdout.splitlines() if 'name=retrain_' in l]
chk('FROM 을 주면 그 가중치에서 이어 학습', r2.returncode == 0 and tr2 and 'model=runs/old/weights/best.pt' in tr2[0], (r2.returncode, tr2))
chk('LR0·PATIENCE 인자가 들어간다', tr2 and 'lr0=0.001' in tr2[0] and 'patience=30' in tr2[0], tr2)
chk('TAG 에 날짜가 없으면 앞에 붙이고 seed 를 뒤에', tr2 and ('name=retrain_%s_newlabels_s3' % day) in tr2[0], tr2)
r3 = subprocess.run(['bash', str(RT)], env=dict(env2, TAG='261130_c2'), capture_output=True, text=True, timeout=60)
chk('TAG 에 날짜가 이미 있으면 그대로', 'name=retrain_261130_c2_s3' in r3.stdout, r3.stdout[-300:])
after = sorted(os.listdir(T/'ai_helper')) + sorted(os.listdir(T/'ai_helper'/'draft'))
chk('dry-run 은 파일·폴더를 하나도 안 만든다', before == after, set(after) ^ set(before))
envg = dict(os.environ, LABELTOOL_DATA_ROOT='/없는/폴더'); envg.pop('GPUS', None); envg.pop('DRY_RUN', None)
rg = subprocess.run(['bash', str(RT)], env=envg, capture_output=True, text=True, timeout=60)
chk('진짜 실행은 예전처럼 GPUS 가 없으면 멈춘다', rg.returncode != 0 and 'GPUS' in (rg.stderr + rg.stdout), rg.stderr[-200:])

# ── ② predict.py — 가짜 ultralytics 로 ─────────────────────────────────
P = D/'pred'
(P/'ai_helper'/'draft').mkdir(parents=True)
shutil.copy(T/'ai_helper'/'draft'/'predict.py', P/'ai_helper'/'draft'/'predict.py')
(P/'app'/'core').mkdir(parents=True)
(P/'app'/'core'/'__init__.py').write_text('')
(P/'app'/'core'/'paths.py').write_text(
    'import os\nDATA_DIR = %r\n' % str(P/'data') +
    'def img_path(f, s): return "/img/%s/%s.png" % (f, s)\n'
    'def stems_of(f): return ["p1", "p2"] if f == "peach" else []\n', encoding='utf-8')
fake = P/'fake'; (fake/'ultralytics').mkdir(parents=True)
(fake/'ultralytics'/'__init__.py').write_text('''
import numpy as np
class _T:
    def __init__(self, a): self.a = np.asarray(a)
    def cpu(self): return self
    def numpy(self): return self.a
class _M:
    def __init__(self, d): self.data = _T(d)
class _B:
    def __init__(self, c): self.conf = _T(c)
class _R:
    def __init__(self, k):
        self.orig_shape = (8, 8)
        if k == 0:
            m = np.zeros((2, 8, 8)); m[0, 0:6, 0:6] = 1; m[1, 6:8, 6:8] = 1   # 큰 것(0.9) · 작은 것(0.3)
            self.masks = _M(m); self.boxes = _B([0.9, 0.3])
        else:
            self.masks = None; self.boxes = None
class YOLO:
    def __init__(self, w): self.w = w
    def predict(self, paths, **kw): return [_R(i) for i, _ in enumerate(paths)]
''', encoding='utf-8')
pe = dict(os.environ, PYTHONPATH=str(fake), ONLY='peach', DRAFT_DIR='draft_t')
rp = subprocess.run([sys.executable, str(P/'ai_helper'/'draft'/'predict.py'), 'w.pt'], env=pe, capture_output=True, text=True, timeout=120)
chk('predict.py 가 돈다(가짜 모델)', rp.returncode == 0, rp.stderr[-400:])
od = P/'data'/'peach'/'draft_t'
cj = json.loads((od/'p1.conf.json').read_text()) if (od/'p1.conf.json').exists() else {}
lab = np.array(Image.open(od/'p1.png')) if (od/'p1.png').exists() else None
chk('초벌 PNG 는 예전 형식(uint16 번호)', lab is not None and lab.dtype == np.uint16 and int(lab[0, 0]) == 1 and int(lab[7, 7]) == 2, None if lab is None else (lab.dtype, lab[0, 0], lab[7, 7]))
chk('옆에 <stem>.conf.json — 번호별 신뢰도(큰 것=1번 0.9 · 작은 것=2번 0.3)', cj.get('v') == 1 and cj.get('conf') == {'1': 0.9, '2': 0.3}, cj)
cj2 = json.loads((od/'p2.conf.json').read_text()) if (od/'p2.conf.json').exists() else None
chk('열매가 없는 사진도 빈 신뢰도 파일', cj2 is not None and cj2.get('conf') == {}, cj2)
chk('임시 파일이 남지 않는다', not list(od.glob('*.tmp')))

# ── ③~④ 서버 (임시 app 사본) ───────────────────────────────────────────
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__', 'config', '_backup_*'))
STEMS = ['a1', 'a2', 'a3', 'a4']
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    p = D/'fixture'/fruit/'images'
    p.mkdir(parents=True)
    for s in STEMS:
        Image.new('RGB', (16, 16)).save(p/(s + '.png'))
COND = D/'app'/'config'/'conditions.json'
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
os.environ['LABELTOOL_CONDITIONS'] = str(COND)
sys.path.insert(0, str(D/'app'))
import server   # noqa: E402
c = server.app.test_client()

r = c.get('/draft?fruit=peach&stem=a1&kind=conf')
chk('초벌이 없으면 kind=conf 404', r.status_code == 404, r.status_code)
dd = D/'data'/'peach'/'draft_v2'; dd.mkdir(parents=True)
Image.new('I;16', (16, 16)).save(dd/'a1.png')
r = c.get('/draft?fruit=peach&stem=a1&kind=conf')
chk('초벌은 있는데 신뢰도 파일이 없으면 404 «신뢰도 정보 없음»', r.status_code == 404 and (r.get_json() or {}).get('error') == '신뢰도 정보 없음', r.data[:200])
(dd/'a1.conf.json').write_text(json.dumps({'v': 1, 'conf': {'1': 0.42}}))
r = c.get('/draft?fruit=peach&stem=a1&kind=conf')
chk('신뢰도 파일이 있으면 200 + 내용', r.status_code == 200 and r.get_json().get('conf') == {'1': 0.42} and r.headers.get('X-Draft-Version') == 'draft_v2', r.data[:200])
d3 = D/'data'/'peach'/'draft_v3'; d3.mkdir(parents=True)
Image.new('I;16', (16, 16)).save(d3/'a1.png')
r = c.get('/draft?fruit=peach&stem=a1&kind=conf')
chk('더 앞선 초벌(draft_v3)에 신뢰도가 없으면 옆 폴더 것을 섞어 주지 않는다(404)', r.status_code == 404, r.status_code)
r = c.get('/draft?fruit=peach&stem=a1&kind=conf&ver=draft_v2')
chk('ver=draft_v2 로 그 폴더 것을 고를 수 있다', r.status_code == 200, r.status_code)
r = c.get('/draft?fruit=peach&stem=a1&kind=conf&ver=../x')
chk('이상한 ver 는 무시(우선순위대로)', r.status_code == 404, r.status_code)
chk('PNG 초벌(/draft)은 예전 그대로', c.get('/draft?fruit=peach&stem=a1').headers.get('X-Draft-Version') == 'draft_v3')

wl = D/'app'/'logs'/'worklog.jsonl'
last = lambda: json.loads(wl.read_text(encoding='utf-8').splitlines()[-1])
base = {'fruit': 'peach', 'stem': 'a1', 'action': 'save', 'by': '검토시험'}
c.post('/api/worklog', json=base); chk('review_mode 없이 보내면 full(예전 화면)', last().get('review_mode') == 'full', last())
chk('조건표 없으면 review_mode_assigned 칸 없음', 'review_mode_assigned' not in last())
c.post('/api/worklog', json={**base, 'review_mode': 'suspect_only'}); chk('suspect_only 그대로 남음', last().get('review_mode') == 'suspect_only', last())
for bad in ('ALL', 5, None, '../x'):
    c.post('/api/worklog', json={**base, 'review_mode': bad}); chk('이상한 review_mode %r → full' % (bad,), last().get('review_mode') == 'full', last())
chk('condition 칸은 그대로(unassigned)', last().get('condition') == 'unassigned', last())
it = c.get('/api/item?fruit=peach&stem=a1').get_json()
chk('조건표 없으면 /api/item review_mode ""', it.get('review_mode') == '' and it.get('condition') == 'unassigned', it.get('review_mode'))

# ⑤ assign_conditions
AS = T/'scripts'/'assign_conditions.py'
cenv = dict(os.environ)
r0 = subprocess.run([sys.executable, str(AS), '--fruit', 'peach', '--out', str(D/'c0.json')], env=cenv, capture_output=True, text=True)
c0 = json.loads((D/'c0.json').read_text()) if r0.returncode == 0 else {}
chk('옵션 없으면 예전 표(검토 방식 칸 없음)', r0.returncode == 0 and 'review_mode' not in c0 and 'review_modes' not in c0, r0.stderr[-300:])
r1 = subprocess.run([sys.executable, str(AS), '--fruit', 'peach', '--out', str(COND), '--review-mode', 'split'], env=cenv, capture_output=True, text=True)
c1 = json.loads(COND.read_text()) if r1.returncode == 0 else {}
rm = (c1.get('review_modes') or {}).get('peach') or {}
chk('--review-mode split → 묶음마다 full/suspect_only', r1.returncode == 0 and set(rm.values()) <= {'full', 'suspect_only'} and len(rm) == len(c1['groups']['peach']), (r1.stderr[-300:], rm))
chk('split 의 조건 칸은 옵션 없을 때와 같다(같은 seed)', c1.get('groups') == c0.get('groups'))
nfull = sum(1 for v in rm.values() if v == 'full')
chk('split 은 반반(차이 조건 수 이하)', abs(nfull - (len(rm) - nfull)) <= 4, (nfull, len(rm)))
g1 = c1['photo_group']['peach']['a2']
it = c.get('/api/item?fruit=peach&stem=a2').get_json()
chk('/api/item review_mode = 표의 묶음 값', it.get('review_mode') == rm[g1], (it.get('review_mode'), rm[g1]))
c.post('/api/worklog', json={**base, 'stem': 'a2'})
chk('기록에 review_mode_assigned(표) · review_mode(실제, full)', last().get('review_mode_assigned') == rm[g1] and last().get('review_mode') == 'full', last())
r2 = subprocess.run([sys.executable, str(AS), '--fruit', 'peach', '--out', str(COND), '--review-mode', 'suspect_only', '--force'], env=cenv, capture_output=True, text=True)
it = c.get('/api/item?fruit=peach&stem=a3').get_json()
chk('--review-mode suspect_only → 모든 사진 suspect_only', r2.returncode == 0 and it.get('review_mode') == 'suspect_only', (r2.stderr[-200:], it.get('review_mode')))

# ⑥ 그림판 정적 파일
js = (T/'app'/'static'/'paint'/'paint.js').read_text(encoding='utf-8')
html = (T/'app'/'static'/'paint'/'index.html').read_text(encoding='utf-8')
chk('그림판: «의심 열매만 보기» 단추·이전/다음·기준 칸', all(x in html for x in ('id="sus-on"', 'id="sus-prev"', 'id="sus-next"', 'id="sus-thr"')))
chk('그림판: 단추 처음 글자 «신뢰도 정보 없음» + disabled', 'id="sus-on" aria-pressed="false" disabled>신뢰도 정보 없음<' in html)
chk('그림판: 기준 기본값 0.5', 'id="sus-thr" type="number" min="0.05" max="0.95" step="0.05" value="0.5"' in html)
chk('그림판: 작업 기록에 review_mode', 'review_mode: S.reviewMode === "suspect_only" ? "suspect_only" : "full"' in js)
chk('그림판: 신뢰도는 /draft?kind=conf 로', '&kind=conf' in js)
chk('그림판: 예전 draft_version 칸 그대로', 'draft_version: S.draftVer || "none"' in js)
print(f'통과 {P_OK[0]} / 실패 {len(P_BAD)}')
sys.exit(1 if P_BAD else 0)
