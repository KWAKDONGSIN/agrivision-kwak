# 박성문 폴더 이름 바꿈(09-28) 뒤에도 옛 이름만 있는 사본에서 번호 초벌·정답 csv·검수 csv 가 읽히는지 검증한다(0929 C03).
import os
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np
from PIL import Image

T = Path(__file__).resolve().parents[2]
D = Path(tempfile.mkdtemp(prefix='park_', dir=T/'tests/_sandbox'))
shutil.copytree(T/'app', D/'app', ignore=shutil.ignore_patterns('logs', 'cache', '__pycache__', '_backup_*'))
shutil.copytree(T/'export', D/'export', ignore=shutil.ignore_patterns('__pycache__', '_backup_*'))
for fruit in ('peach', 'grape', 'apple', 'blueberry'):
    p = D/'fixture'/fruit/'images'
    p.mkdir(parents=True)
    Image.new('RGB', (8, 8)).save(p/'a1.png')
os.environ['LABELTOOL_DATA_ROOT'] = str(D/'fixture')
os.environ['LABELTOOL_PASSWORD'] = ''
sys.path.insert(0, str(D/'app'))
sys.path.insert(0, str(D/'export'))
import server
from api import instances as INST, team_review as TR
import export_dataset as EX

P = D/'park'                                    # 가짜 PARK — 실폴더는 건드리지 않는다
BO = P/'bbox_outputs'


def u16(path, ids):
    path.parent.mkdir(parents=True, exist_ok=True)
    a = np.zeros((8, 8), np.uint16)
    for i, v in enumerate(ids):
        a[i, :] = v
    Image.fromarray(a).save(path)


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


# 블루베리: 옛 이름 `all/` 에만 초벌 + 새 이름 폴더는 비어 있음(부분 복사) → 파일 단위로 옛 것
u16(BO/'blueberry/all/instance_maps/a1.png', [1, 2])
(BO/'blueberry/추정상자/instance_maps').mkdir(parents=True)
# 복숭아: 둘 다 있음 → 새 것
u16(BO/'peach/all/instance_maps/a1.png', [1])
u16(BO/'peach/추정상자/instance_maps/a1.png', [1, 2, 3])
# 사과: 정답 csv·검수 csv 모두 옛 이름만
put(BO/'apple/gt_boxes/csv/detections.csv', 'image_name,x0\na1.png,1\na1.png,2\na2,3\n')
put(P/'apple_check/confirmed_errors.csv', 'idx,stem,verdict,x0,y0,x1,y1\n1,a1,err,0,0,4,4\n')
put(P/'apple_check/review_list.csv', 'stem,inst_ids,x0,y0,x1,y1\na1,3,0,0,4,4\n')
put(P/'apple_check/suspects_x.csv', 'stem,inst_ids,x0,y0,x1,y1\na1,5,1,1,2,2\n')

INST.SEED_DIRS = {f: str(BO/f/'추정상자/instance_maps') for f in ('blueberry', 'peach')}
INST.ERROR_CSV = {'apple': str(P/'사과 bbox전 instance 라벨 점검/confirmed_errors.csv')}
TR.APPLE = P/'사과 bbox전 instance 라벨 점검'
EX.GT_CSV = str(BO) + '/%s/정답상자/csv/detections.csv'
EX._gt_cache.clear()
c = server.app.test_client()
n = 0

# ① 번호 초벌 — 옛 이름만 있어도 source_of·seed_source_of·_src_path 가 값을 돌려줌
old_bb = str(BO/'blueberry/all/instance_maps/a1.png')
assert INST.source_of('blueberry', 'a1') == (old_bb, 'seed'), INST.source_of('blueberry', 'a1')
assert INST.seed_source_of('blueberry', 'a1') == 'team:박성문'
assert INST._src_path('blueberry', 'a1') == old_bb
e1 = INST.inst_etag('blueberry', 'a1', 'x')
os.utime(old_bb, (1, 1))                        # 옛 초벌이 바뀌면 지문도 바뀜 = 지문이 그 파일을 봄
assert INST.inst_etag('blueberry', 'a1', 'x') != e1
n += 1
# ② 새 이름이 있으면 새 것이 먼저
assert INST.source_of('peach', 'a1') == (str(BO/'peach/추정상자/instance_maps/a1.png'), 'seed')
n += 1
# ③ 둘 다 없는 사진은 초벌 아님(실폴더로 새지 않음)
assert INST.seed_png('blueberry', 'zz') is None and INST.seed_png('apple', 'a1') is None
assert INST.park_pick(str(P/'없음/추정상자/x.png')) == str(P/'없음/추정상자/x.png')
n += 1
# ④ 정답 개수 csv — 옛 `gt_boxes/` 에서 셈
assert EX.gt_counts('apple') == {'a1': 2, 'a2': 1}, EX.gt_counts('apple')
assert EX.gt_counts('peach') == {}
n += 1
# ⑤ 번호 오류 csv·검수 목록 — 옛 `apple_check/` 에서 읽음
j = c.get('/api/instance_errors?fruit=apple').get_json()
assert len(j['rows']) == 1 and j['source'].endswith('apple_check/confirmed_errors.csv'), j
j = c.get('/api/team_review?fruit=apple&stem=a1').get_json()
assert j['ok'] and j['queue'] == ['a1'] and {r['source'] for r in j['rows']} == {'review_list.csv', 'suspects_x.csv'}, j
n += 1
# ⑥ 새 이름 폴더에 review_list.csv 가 생기면 그쪽만 읽음(옛 suspects 는 섞이지 않음)
put(TR.APPLE/'review_list.csv', 'stem,inst_ids,x0,y0,x1,y1\na9,1,0,0,1,1\n')
j = c.get('/api/team_review?fruit=apple').get_json()
assert j['queue'] == ['a9'], j
n += 1
print(f'통과 {n} / 실패 0')
