# 261129 E12: 되돌리기(/api/revert · /api/revert_instances · 상자 0개 저장)가 성공하면 그 사람의 이름별 사본
# (data_by_user/<이름>/<과일>/<sub>/<stem>.*)이 <stem>.reverted_<시각>.<확장자> 로 바뀌고, 남의 사본은 그대로이며,
# pilot_agreement.py 가 되돌린 사본을 건너뛰는지 본다. 그림판 ?pilot=1(원본에서 시작)도 확인한다.
import base64
import importlib.util
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np
from PIL import Image

T = Path(__file__).resolve().parents[2]
(T/'tests/_sandbox').mkdir(parents=True, exist_ok=True)
D = Path(tempfile.mkdtemp(prefix='revert_', dir=T/'tests/_sandbox'))
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__', 'config', '_backup_*'))
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    for sub in ('images', 'masks'):
        (D/'fixture'/fruit/sub).mkdir(parents=True)
    Image.new('RGB', (32, 32)).save(D/'fixture'/fruit/'images'/'probe.png')
    m = np.zeros((32, 32), np.uint8); m[4:20, 4:20] = 255
    Image.fromarray(m).save(D/'fixture'/fruit/'masks'/'probe.png')
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
os.environ['LABELTOOL_CONDITIONS'] = str(D/'none.json')
sys.path.insert(0, str(D/'app'))
import server   # noqa: E402

P_OK, P_BAD = [0], []


def chk(name, cond, info=''):
    if cond:
        P_OK[0] += 1
    else:
        P_BAD.append(name); print('실패:', name, info)


c = server.app.test_client()
UD = D/'data_by_user'
A, B = '되돌림가', '되돌림나'
q = {'fruit': 'peach', 'stem': 'probe'}
ls = lambda who, sub: sorted(p.name for p in (UD/who/'peach'/sub).glob('*')) if (UD/who/'peach'/sub).is_dir() else []
m = np.zeros((32, 32), np.uint8); m[2:10, 2:10] = 255
buf = io.BytesIO(); Image.fromarray(m).save(buf, format='PNG')
png = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()

# ① 마스크: 두 사람이 저장 → A 가 되돌림 → A 사본만 reverted_ · B 사본은 그대로
for who in (A, B):
    r = c.post('/api/save', json={**q, 'by': who, 'action': 'fixed', 'png': png})
    chk('마스크 저장 200 (%s)' % who, r.status_code == 200, r.data[:200])
chk('저장 → 이름별 사본 생김', ls(A, 'masks_fixed') == ['probe.png'] and ls(B, 'masks_fixed') == ['probe.png'], (ls(A, 'masks_fixed'), ls(B, 'masks_fixed')))
r = c.post('/api/revert', json={**q, 'by': A})
chk('/api/revert 200', r.status_code == 200, r.data[:200])
la = ls(A, 'masks_fixed')
chk('A 사본 → probe.reverted_<시각>.png', len(la) == 1 and la[0].startswith('probe.reverted_') and la[0].endswith('.png'), la)
chk('B 사본은 그대로', ls(B, 'masks_fixed') == ['probe.png'])
# 같은 초에 다시 저장·되돌림 → 이름이 겹치지 않는다(_2)
c.post('/api/save', json={**q, 'by': A, 'action': 'fixed', 'png': png}); c.post('/api/revert', json={**q, 'by': A})
la = ls(A, 'masks_fixed')
chk('두 번 되돌림 → reverted 두 개 · 원래 이름 없음', len(la) == 2 and all('.reverted_' in n for n in la), la)
r = c.post('/api/revert', json={**q, 'by': '사본없는사람'})
chk('사본이 없는 사람의 되돌림도 200', r.status_code == 200)

# ② 번호: 번호 + 이진 사본이 함께 reverted_
u16 = np.zeros((32, 32), np.uint16); u16[2:10, 2:10] = 1; u16[12:20, 12:20] = 2
ib = io.BytesIO(); Image.fromarray(u16).save(ib, format='PNG')
r = c.post('/api/save_instances', json={**q, 'by': B, 'png': 'data:image/png;base64,' + base64.b64encode(ib.getvalue()).decode(), 'counts': {}})
chk('번호 저장 200', r.status_code == 200, r.data[:300])
chk('번호 저장 → instances_fixed 사본', ls(B, 'instances_fixed') == ['probe.png'], ls(B, 'instances_fixed'))
r = c.post('/api/revert_instances', json={**q, 'by': B})
chk('/api/revert_instances 200', r.status_code == 200, r.data[:200])
chk('번호 사본 reverted_', [n for n in ls(B, 'instances_fixed') if '.reverted_' in n] and 'probe.png' not in ls(B, 'instances_fixed'), ls(B, 'instances_fixed'))
chk('이진 사본도 reverted_', 'probe.png' not in ls(B, 'masks_fixed') and any('.reverted_' in n for n in ls(B, 'masks_fixed')), ls(B, 'masks_fixed'))

# ③ 상자: 저장 → 0개 저장(= 되돌리기) → 사본 reverted_.json
r = c.post('/api/boxes', json={**q, 'by': A, 'boxes': [{'xyxy': [2, 2, 12, 12]}]})
chk('상자 저장 200 · 사본', r.status_code == 200 and ls(A, 'boxes') == ['probe.json'], (r.data[:200], ls(A, 'boxes')))
r = c.post('/api/boxes', json={**q, 'by': A, 'boxes': []})
lb = ls(A, 'boxes')
chk('상자 전부 지움 → probe.reverted_<시각>.json', r.status_code == 200 and len(lb) == 1 and lb[0].startswith('probe.reverted_') and lb[0].endswith('.json'), lb)

# ④ pilot_agreement.py 는 되돌린 사본·임시 파일을 건너뛴다
spec = importlib.util.spec_from_file_location('pilot_agreement_t', str(T/'scripts'/'pilot_agreement.py'))
pa = importlib.util.module_from_spec(spec); spec.loader.exec_module(pa)
x = D/'pa'; x.mkdir()
for n in ('s1.png', 's2.reverted_20261129_120000.png', 's3.png.tmp1.2', 'note.txt'):
    (x/n).write_bytes(b'')
chk('saved_names: 되돌린 사본·임시 빼고', pa.saved_names(str(x)) == {'s1.png'}, pa.saved_names(str(x)))
chk('saved_names: 없는 폴더 → 빈 집합', pa.saved_names(str(x/'없음')) == set())
from api import usercopy   # noqa: E402
chk('is_reverted', usercopy.is_reverted('a/b/s.reverted_1.png') and not usercopy.is_reverted('s.png'))

# ⑤ 그림판 ?pilot=1 — 열기·미리 받기가 원본 길(loadBundle(..., true))을 쓴다 · 주소에 없으면 예전과 같다
js = (T/'app'/'static'/'paint'/'paint.js').read_text(encoding='utf-8')
chk('PILOT 은 주소 ?pilot=1 일 때만', 'const PILOT = new URLSearchParams(location.search).get("pilot") === "1";' in js)
chk('열기: fromOriginal || PILOT', 'loadBundle(f, stem, fromOriginal || PILOT)' in js)
chk('미리 받기·지문 다름: PILOT', 'loadBundle(S.fruit, stem, PILOT)' in js and 'loadBundle(f, stem, PILOT, item)' in js)
chk('예전 false 호출이 남지 않음', 'loadBundle(S.fruit, stem, false)' not in js and 'loadBundle(f, stem, false, item)' not in js)
print(f'통과 {P_OK[0]} / 실패 {len(P_BAD)}')
sys.exit(1 if P_BAD else 0)
