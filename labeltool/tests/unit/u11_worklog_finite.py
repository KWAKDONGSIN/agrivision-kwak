# /api/worklog 가 NaN·Infinity 숫자를 0 으로 바꿔 표준 JSON 한 줄만 적는지 검증한다(0925 C24).
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from PIL import Image

T = Path(__file__).resolve().parents[2]
D = Path(tempfile.mkdtemp(prefix='worklog_', dir=T/'tests/_sandbox'))
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__'))
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    p = D/'fixture'/fruit/'images'
    p.mkdir(parents=True)
    Image.new('RGB', (32, 32)).save(p/'probe.png')
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
sys.path.insert(0, str(D/'app'))
import server
c = server.app.test_client()
wl = D/'app'/'logs'/'worklog.jsonl'
base = {'fruit': 'peach', 'stem': 'probe', 'action': 'save', 'by': '기록시험'}
n = 0
for bad in ('NaN', 'nan', 'Infinity', '-Infinity', 'inf'):
    r = c.post('/api/worklog', json={**base, 'active_s': bad, 'edits': bad})
    assert r.status_code == 200, (bad, r.status_code, r.data[:200])
    line = wl.read_text(encoding='utf-8').splitlines()[-1]
    row = json.loads(line, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    assert row['active_s'] == 0 and row['edits'] == 0, (bad, row)
    n += 1
r = c.post('/api/worklog', json={**base, 'active_s': 12.34, 'edits': '3', 'sam': -5, 'wall_s': 9e9})
row = json.loads(wl.read_text(encoding='utf-8').splitlines()[-1])
assert r.status_code == 200 and row['active_s'] == 12.3 and row['edits'] == 3 and row['sam'] == 0 and row['wall_s'] == 1e6, row
n += 1
# 0929 U02: 저장 줄에 kind(edits 0 = confirm_only) · 빼기 줄엔 없음 · kind 없는 옛 줄은 edits 로 다시 셈 · 한 번 고치면 계속 «고침»
r = c.post('/api/worklog', json={**base, 'stem': 'probe', 'edits': 0})
assert json.loads(wl.read_text(encoding='utf-8').splitlines()[-1])['kind'] == 'confirm_only'
c.post('/api/worklog', json={**base, 'action': 'exclude'})
assert 'kind' not in json.loads(wl.read_text(encoding='utf-8').splitlines()[-1])
with open(wl, 'a', encoding='utf-8') as f:
    f.write(json.dumps({'fruit': 'grape', 'stem': 'old0', 'action': 'save', 'edits': 0}) + '\n')
    f.write(json.dumps({'fruit': 'grape', 'stem': 'old1', 'action': 'save', 'edits': 2}) + '\n')
    f.write(json.dumps({'fruit': 'grape', 'stem': 'old1', 'action': 'save', 'edits': 0}) + '\n')
    f.write('망가진 줄\n')
k = c.get('/api/worklog_kinds?fruit=grape').get_json()['by_stem']
assert k == {'old0': 'confirm_only', 'old1': 'edit'}, k
# peach probe: 앞의 NaN 줄(edits 0)들 뒤에 edits 3 저장이 있으니 «고침»
assert c.get('/api/worklog_kinds?fruit=peach').get_json()['by_stem'] == {'probe': 'edit'}
assert c.get('/api/worklog_kinds?fruit=nope').status_code == 400
# 0929 C04: changed(bool)를 보내면 edits 대신 그것으로 — undo 로 바꾼 저장(edits 0)도 고침 · 'yes' 같은 문자열은 무시
last = lambda: json.loads(wl.read_text(encoding='utf-8').splitlines()[-1])
c.post('/api/worklog', json={**base, 'stem': 'probe', 'edits': 0, 'changed': True}); assert last()['kind'] == 'edit' and last()['changed'] is True
c.post('/api/worklog', json={**base, 'stem': 'probe', 'edits': 3, 'changed': False}); assert last()['kind'] == 'confirm_only'
c.post('/api/worklog', json={**base, 'stem': 'probe', 'edits': 0, 'changed': 'yes'}); assert last()['kind'] == 'confirm_only' and 'changed' not in last()
n += 1
print(f'통과 {n} / 실패 0')
