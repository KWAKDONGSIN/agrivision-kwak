# 261208: status.json 이 깨져 있으면 저장이 멈추고 파일을 덮어쓰지 않는지 본다(예전엔 빈 사전 + 한 줄로 덮어써 판정이 통째로 사라졌다).
import os
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np
from PIL import Image

T = Path(__file__).resolve().parents[2]
(T/'tests/_sandbox').mkdir(parents=True, exist_ok=True)
D = Path(tempfile.mkdtemp(prefix='strict_', dir=T/'tests/_sandbox'))
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__', 'config', '_backup_*'))
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    for sub in ('images', 'masks'):
        (D/'fixture'/fruit/sub).mkdir(parents=True)
    Image.new('RGB', (32, 32)).save(D/'fixture'/fruit/'images'/'probe.png')
    Image.fromarray(np.zeros((32, 32), np.uint8)).save(D/'fixture'/fruit/'masks'/'probe.png')
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
os.environ['LABELTOOL_CONDITIONS'] = str(D/'none.json')
sys.path.insert(0, str(D/'app'))
import server   # noqa: E402
from core.paths import status_file   # noqa: E402
from core.status_store import read_status   # noqa: E402

P_OK, P_BAD = [0], []


def chk(name, cond, info=''):
    if cond:
        P_OK[0] += 1
    else:
        P_BAD.append(name); print('실패:', name, info)


c = server.app.test_client()
p = status_file('peach')
os.makedirs(os.path.dirname(p), exist_ok=True)
broken = '{"a": {"status": "ok"}, "b": {"status": "exclude"'   # 쓰다 만 파일
Path(p).write_text(broken, encoding='utf-8')

r = c.post('/api/status', json={'fruit': 'peach', 'stem': 'probe', 'status': 'ok', 'by': '시험'})
chk('깨진 status.json 에 저장 → 500', r.status_code == 500, (r.status_code, r.get_data(as_text=True)[:200]))
chk('깨진 파일을 덮어쓰지 않음', Path(p).read_text(encoding='utf-8') == broken)
chk('읽기 화면은 예전처럼 빈 사전', read_status('peach') == {})
try:
    read_status('peach', strict=True); chk('strict 읽기는 예외', False)
except RuntimeError:
    chk('strict 읽기는 예외', True)

os.remove(p)   # 파일이 없으면 strict 여도 빈 사전에서 시작해 정상 저장
r = c.post('/api/status', json={'fruit': 'peach', 'stem': 'probe', 'status': 'ok', 'by': '시험'})
chk('파일 없음 → 정상 저장', r.status_code == 200 and read_status('peach').get('probe', {}).get('status') == 'ok',
    (r.status_code, read_status('peach')))

# 번호 저장 도중(판정을 한 번 쓴 직후) 다른 사람이 Enter 로 확정 → 저장이 끝난 뒤에도 그 확정이 남아야 한다
import base64, io, threading   # noqa: E401,E402
from core import status_store   # noqa: E402
u16 = np.zeros((32, 32), np.uint16); u16[2:10, 2:10] = 1; u16[12:20, 12:20] = 2
ib = io.BytesIO(); Image.fromarray(u16).save(ib, format='PNG')
real_write, fired = status_store.write_status, []


def write_then_confirm(fruit, data):
    real_write(fruit, data)
    if not fired:   # 저장 쪽 첫 쓰기 바로 뒤에 남의 확정을 끼워 넣는다
        fired.append(1)
        t = threading.Thread(target=status_store.confirm_status, args=('peach', [('probe', 'ok')], '남', '', 'mask'))
        t.start(); t.join(0.5)   # 고친 뒤엔 판정 잠금에 막혀 기다린다(저장이 끝난 뒤 들어간다)
        fired.append(t)


status_store.write_status = write_then_confirm
r = c.post('/api/save_instances', json={'fruit': 'peach', 'stem': 'probe', 'by': '시험',
                                        'png': 'data:image/png;base64,' + base64.b64encode(ib.getvalue()).decode(), 'counts': {}})
status_store.write_status = real_write
if len(fired) > 1:
    fired[1].join(5)
e = read_status('peach').get('probe', {})
chk('번호 저장 200', r.status_code == 200, r.get_data(as_text=True)[:200])
chk('저장 사이에 들어온 남의 마스크 확정이 지워지지 않음', e.get('confirmed') is not None, e)

# 기록 덧붙이기: 앞 줄이 쓰다 끊겼어도 새 기록은 제 줄에 들어간다
from core.util import append_line   # noqa: E402
lg = D/'wl.jsonl'
lg.write_bytes('{"a": 1}\n{"b": 2'.encode('utf-8'))   # 마지막 줄이 반쪽
append_line(str(lg), '{"c": 3}')
append_line(str(lg), '{"d": 4}', sync=True)
lines = lg.read_text(encoding='utf-8').split('\n')
chk('반쪽 줄 뒤 새 기록은 따로 한 줄', lines == ['{"a": 1}', '{"b": 2', '{"c": 3}', '{"d": 4}', ''], lines)
append_line(str(D/'new.jsonl'), '{"e": 5}')
chk('빈 파일에도 한 줄', (D/'new.jsonl').read_text(encoding='utf-8') == '{"e": 5}\n')

shutil.rmtree(D, ignore_errors=True)
print(f'통과 {P_OK[0]} / 실패 {len(P_BAD)}')
sys.exit(1 if P_BAD else 0)
