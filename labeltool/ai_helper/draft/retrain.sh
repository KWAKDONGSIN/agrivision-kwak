#!/bin/bash
# 초벌 모델 재학습 한 번 — 데이터 만들기 → 촬영 단위 분할(검증은 사람 정답만) → 스모크 → 학습 → 같은 실행의 가중치로 평가
# 작성: 2026-11-28. 띄우기: tmux new -d -s retrain 'TAG=261201 GPUS=0,1 bash retrain.sh'
# 한 실행의 모든 산출물은 이름 하나(NAME = 날짜_TAG_s<seed>)로 묶인다: ../yolo_ds_$NAME · ../yolo_ds_${NAME}_split · runs/retrain_$NAME · result_$NAME.txt
# 261202 (261130 C2 결론 반영 — 261130_C2재설계/261130_C2_결과정리.md):
#   · 기본 = 기본 가중치(MODEL, 기본 yolo11m-seg.pt)에서 **처음부터** 학습. 이전 모델에서 이어 학습은 200장에서 −0.014(5 seed 모두 짐).
#   · 이어 학습은 옵션: FROM=<가중치.pt> 를 주면 그 가중치에서 시작한다.
#   · 학습률을 직접 준다: LR0(기본 0.0005) · OPTIMIZER(기본 AdamW). auto 는 1클래스 소량에서 0.002 로 무너졌다(C2 파일럿).
#     (optimizer=auto 이면 ultralytics 가 lr0 를 무시하므로 lr0 를 쓰려면 AdamW·SGD 처럼 이름을 줘야 한다)
#   · PATIENCE(기본 15 = 예전 그대로) 도 인자로 바꿀 수 있다.
#   · DRY_RUN=1 이면 아무것도 만들지 않고 돌릴 명령만 보여 준다(GPUS 없어도 된다).
# 사람 라벨·옛 초벌(draft*)·옛 runs 는 건드리지 않는다. 화면의 초벌을 바꾸는 일(predict → draft_*)은 여기서 하지 않는다.
set -u
cd "$(dirname "$0")"; export YOLO_OFFLINE=1
DAY=$(date +%y%m%d)
TAG=${TAG:-$DAY}
FRUITS=${FRUITS:-"apple blueberry peach"}       # 포도는 이번에 보류(교수님 2026-11-28) — 넣으려면 FRUITS 로 준다
DRY_RUN=${DRY_RUN:-0}
if [ "$DRY_RUN" = 1 ]; then GPUS=${GPUS:-0}; else
GPUS=${GPUS:?빈 GPU 번호를 GPUS=0,1 처럼 주세요(nvidia-smi 로 먼저 확인, 남의 프로세스는 끄지 않는다)}; fi
PY=${PY:-/data/project/2026summer/kds0206/envs/labelai/bin/python}; Y=${Y:-/data/project/2026summer/kds0206/envs/labelai/bin/yolo}   # 261129: 학습 환경은 홈이 아니라 /data 에 있다
IMGSZ=${IMGSZ:-1280}; EPOCHS=${EPOCHS:-40}; BATCH=${BATCH:-12}
SEED=${SEED:-0}   # 261129: 같은 설정을 다른 seed 로 반복해 흔들림을 보려고(기본 0 = ultralytics 기본값과 같음)
MODEL=${MODEL:-yolo11m-seg.pt}      # 261202: 처음부터 학습할 기본 가중치
FROM=${FROM:-}                      # 261202: 이어 학습할 가중치(.pt). 비우면 MODEL 에서 처음부터(기본)
LR0=${LR0:-0.0005}; OPTIMIZER=${OPTIMIZER:-AdamW}; PATIENCE=${PATIENCE:-15}
if [ -n "$FROM" ]; then
  [ "$DRY_RUN" = 1 ] || [ -f "$FROM" ] || { echo "FROM 가중치가 없음: $FROM"; exit 1; }
  START=$FROM; MODE=이어학습
else START=$MODEL; MODE=처음부터; fi
# 결과 이름에 날짜·seed 를 꼭 넣는다(TAG 에 6자리 날짜가 없으면 앞에 오늘 날짜를 붙인다)
case "$TAG" in *[0-9][0-9][0-9][0-9][0-9][0-9]*) NAME=$TAG ;; *) NAME=${DAY}_$TAG ;; esac
NAME=${NAME}_s$SEED
DR=${LABELTOOL_DATA_ROOT:-$(cat ../../app/logs/last_data_root 2>/dev/null)}
DS=yolo_ds_$NAME; SPLIT=${DS}_split; RUN=retrain_$NAME
LOG=retrain_$NAME.log
[ "$DRY_RUN" = 1 ] && LOG=/dev/null
log() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
exec 3>&1   # dry-run 이 보여 줄 명령은 로그 넘김(>>LOG)과 상관없이 화면으로
run() { if [ "$DRY_RUN" = 1 ]; then echo "  [dry-run] $*" >&3; else "$@"; fi; }
log "설정: $MODE · 시작 가중치 $START · lr0=$LR0 · optimizer=$OPTIMIZER · patience=$PATIENCE · seed=$SEED · imgsz=$IMGSZ · epochs=$EPOCHS · 이름 $NAME"
for x in "../$DS" "../$SPLIT" "runs/$RUN" "runs/smoke_$NAME"; do
  [ -e "$x" ] && { log "$x 가 이미 있음 — 덮어쓰지 않으려고 멈춤(TAG 를 바꾸세요)"; exit 1; }
done

log "1 데이터 만들기: $FRUITS (사진 폴더 $DR)"
run env DS_NAME=$DS LABELTOOL_DATA_ROOT=$DR "$PY" make_yolo_ds.py $FRUITS >> "$LOG" 2>&1 || { log "데이터 만들기 실패"; exit 1; }
log "2 촬영 단위 분할(검증 = 사람 정답만)"
run env SPLIT_SRC=$DS SPLIT_OUT=$SPLIT HUMAN_VAL=1 "$PY" make_session_split.py >> "$LOG" 2>&1 || { log "분할 실패"; exit 1; }
if [ "$DRY_RUN" = 1 ]; then NV=20; NT=0; else
NV=$(ls "../$SPLIT/labels/val" | wc -l); NT=$(ls "../$SPLIT/labels/train" | wc -l); fi
log "  학습 $NT장 · 검증 $NV장"
[ "$NV" -lt 20 ] && { log "검증 사진이 20장보다 적음 — 사람 정답을 더 모은 뒤 돌리세요"; exit 1; }

log "3 스모크(1에폭, 10%)"
run $Y segment train model=$START data=../$SPLIT/data.yaml imgsz=$IMGSZ batch=$BATCH device=$GPUS workers=8 \
  optimizer=$OPTIMIZER lr0=$LR0 project=$PWD/runs name=smoke_$NAME epochs=1 fraction=0.1 plots=False >> "$LOG" 2>&1 || { log "스모크 실패"; exit 1; }
[ "$DRY_RUN" = 1 ] || { tail -1 runs/smoke_$NAME/results.csv | grep -qi nan && { log "스모크 손실 NaN — 멈춤"; exit 1; }; }

log "4 학습($EPOCHS 에폭)"
run $Y segment train model=$START data=../$SPLIT/data.yaml imgsz=$IMGSZ batch=$BATCH device=$GPUS workers=8 \
  optimizer=$OPTIMIZER lr0=$LR0 project=$PWD/runs name=$RUN epochs=$EPOCHS patience=$PATIENCE seed=$SEED plots=True >> "$LOG" 2>&1 || { log "학습 실패"; exit 1; }

log "5 평가(같은 실행의 가중치 runs/$RUN/weights/best.pt · 사람 정답 검증)"
run env CUDA_VISIBLE_DEVICES=${GPUS%%,*} WEIGHTS=runs/$RUN/weights/best.pt DATA=../$SPLIT IMGSZ=$IMGSZ RESULT=result_$NAME.txt \
  "$PY" eval_v4.py >> "$LOG" 2>&1 || { log "평가 실패"; exit 1; }
log "끝 — result_$NAME.txt. 화면 초벌을 바꿀지는 옛 모델과 사람 수정 시간을 비교한 뒤 정한다"
