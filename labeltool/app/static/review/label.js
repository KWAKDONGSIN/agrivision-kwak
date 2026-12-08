// 라벨 의심 화면 동작 — 사진+라벨(빨강)+예측(파랑) 겹쳐 보기 · 틀림/맞음/모르겠음 · Northcutt 2021 집계 (2026-09-28)
// 판정·되돌리기는 서버에서 받은 상태의 판정자·과일·버전·사건 id 로만 보낸다. 이름·과일을 바꾸는 동안과 그림 로딩 중엔 잠근다.
const LB = { st: null, cur: null, busy: false, gen: 0, imgGen: 0, ready: false, locked: true, shown: "", layers: null };
const VERDICT_KO = { wrong: "라벨 틀림", right: "라벨 맞음", unsure: "모르겠음" };
const KEY_VERDICT = { 1: "wrong", 2: "right", 3: "unsure" };
const paintLink = (fruit, stem) => `/#open=${encodeURIComponent(fruit)}/${encodeURIComponent(stem)}`;
const fmt = (v) => (v === null || v === undefined || v === "" ? "-" : Number(v).toFixed(4));

function setButtons() {
  const can = !!(LB.cur && LB.ready && !LB.locked && !LB.busy);
  document.querySelectorAll("[data-verdict]").forEach((b) => { b.disabled = !can; });
  $("#undo").disabled = !(LB.st && LB.st.ready && LB.st.last_event && !LB.locked && !LB.busy);
  document.querySelectorAll("[data-fix]").forEach((s) => { s.disabled = LB.locked || LB.busy; });
}
function lock() { LB.locked = true; setButtons(); }

async function load() {
  lock();
  const fruit = $("#fruit").value || "", by = who();
  const g = ++LB.gen;                     // 늦게 온 옛 응답(다른 과일·이름)이 새 화면을 덮지 않게
  try { const st = await api(`/api/review/label/state?fruit=${encodeURIComponent(fruit)}&by=${encodeURIComponent(by)}`); if (g === LB.gen) show(st); }
  catch (e) { if (g === LB.gen) say("불러오기 실패: " + e.message, "err"); }
}

// Northcutt 2021: «맞음» 이 판정자 과반에 못 미치면 오류. 5명 미만이면 판정 부족(n/5)
function resultText(c, need) {
  return (c.error ? "오류(맞음 과반 미만)" : "오류 아님") + (c.short ? ` · 판정 부족(${c.n}/${need})` : "");
}
function tallyText(c, need) {
  if (!c) return `아직 아무도 판정 안 함 · 판정 부족(0/${need})`;
  return `판정자 ${c.n}명 · 맞음 ${c.right} · 틀림 ${c.wrong} · 모르겠음 ${c.unsure} · ` + resultText(c, need);
}

function clearCanvas() {
  LB.ready = false; LB.shown = ""; LB.layers = null;
  const c = $("#cv"); c.width = 0; c.height = 0; c.dataset.stem = "";
  $("#cap").textContent = "";
}

function show(st) {
  if (st.ready && !st.fruit && st.fruits.length) { fillFruits(st.fruits, "review.label.fruit"); return load(); }
  LB.st = st;
  $("#notready").hidden = st.ready;
  if (!st.ready) {
    $("#notready").textContent = "준비 중 — 라벨 품질 점수표(" + st.source + ")가 아직 없습니다. 실험이 끝나면 이 화면에 나옵니다.";
    $("#card").hidden = true; $("#done").hidden = true; $("#prog").textContent = ""; $("#tally tbody").innerHTML = "";
    LB.cur = null; clearCanvas(); LB.locked = false; setButtons();
    return;
  }
  fillFruits(st.fruits, "review.label.fruit");
  if (st.fruit !== $("#fruit").value || st.by !== who()) return load();     // 그새 이름·과일이 바뀜
  const n = st.items.length, nDone = Object.keys(st.mine).length;
  $("#prog").textContent = `진행 ${nDone}/${n}`;
  $("#ver").textContent = "자료 " + st.ver;
  const i = st.items.findIndex((it) => !(it.stem in st.mine));
  $("#done").hidden = !(i < 0 && n);
  if (i < 0 && n) $("#done").textContent = `이 과일의 ${n}장을 모두 판정했습니다.`;
  renderTable(st);
  renderFix(st.items.map((it, k) => ({ target: it.stem, rank: k + 1, label: it.stem })).filter((r) => r.target in st.mine), st.mine, VERDICT_KO, false);
  LB.cur = i < 0 ? null : st.items[i];
  $("#card").hidden = !LB.cur;
  LB.locked = false;
  if (!who()) say("위 «판정자» 칸에 이름을 먼저 적어 주세요.", "err");
  if (!LB.cur) { clearCanvas(); setButtons(); return; }
  const it = LB.cur;
  $("#pinfo").textContent = `${i + 1}번째 (점수 낮은 순) · 점수 ${fmt(it.score)} · 픽셀 평균 ${fmt(it.mean_px_score)} · 예측↔라벨 Dice ${fmt(it.fg_dice_pred_vs_label)} · 전경 픽셀 라벨 ${it.n_fg_label} / 예측 ${it.n_fg_pred} · 회전 ${it.rotation} · 모델 ${it.model_run}` + (it.has_pred ? "" : " · 예측 마스크 파일 없음");
  $("#ptally").innerHTML = esc(tallyText(st.tally[it.stem], st.need)).replace("오류(맞음 과반 미만)", '<span class="wrongmaj">오류(맞음 과반 미만)</span>');
  $("#open-paint").href = paintLink(st.fruit, it.stem);
  if (LB.shown !== it.stem) loadLayers(st.fruit, it);       // 대상이 바뀌면 이전 그림부터 지운다
  setButtons();
}

function renderTable(st) {
  const rank = new Map(st.items.map((it, k) => [it.stem, k + 1]));
  const rows = st.items.filter((it) => st.tally[it.stem]).map((it) => {
    const c = st.tally[it.stem];
    return `<tr data-stem="${esc(it.stem)}"><td>${rank.get(it.stem)}</td><td>${esc(it.stem)}</td><td>${fmt(it.score)}</td><td>${c.n}</td><td>${c.right}</td><td>${c.wrong}</td><td>${c.unsure}</td>` +
      `<td>${c.error ? '<span class="wrongmaj">오류</span>' : "오류 아님"}${c.short ? ` · 판정 부족(${c.n}/${st.need})` : ""}</td><td><a href="${paintLink(st.fruit, it.stem)}" target="_blank">열기 ↗</a></td></tr>`;
  });
  $("#tally tbody").innerHTML = rows.join("") || '<tr><td colspan="9">아직 판정한 사진이 없습니다.</td></tr>';
}

/* 마스크(0/255 PNG)를 사진 크기로 늘려 그 색의 반투명 층으로 만든다 */
function tint(mask, W, H, rgb) {
  if (!mask) return null;
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const x = c.getContext("2d"); x.imageSmoothingEnabled = false; x.drawImage(mask, 0, 0, W, H);
  const d = x.getImageData(0, 0, W, H), a = d.data;
  for (let k = 0; k < a.length; k += 4) {
    const on = a[k] > 127;
    a[k] = rgb[0]; a[k + 1] = rgb[1]; a[k + 2] = rgb[2]; a[k + 3] = on ? 110 : 0;
  }
  x.putImageData(d, 0, 0);
  return c;
}
// 사진·라벨(·예측이 있으면 예측)이 다 뜬 뒤에만 단추를 켠다. 라벨 마스크 실패를 «빈 라벨» 로 보지 않는다
async function loadLayers(fruit, it) {
  clearCanvas(); LB.shown = it.stem; $("#loadfail").hidden = true; setButtons();
  const g = ++LB.imgGen;
  const q = `fruit=${encodeURIComponent(fruit)}&stem=${encodeURIComponent(it.stem)}&v=${LB.st.ver}`;   // v: 자료가 바뀌면 캐시도 새로
  const [img, lab, pred] = await Promise.all([loadImg(`/api/review/label/file?${q}&which=image`),
    loadImg(`/api/review/label/file?${q}&which=label`), it.has_pred ? loadImg(`/api/review/label/file?${q}&which=pred`) : null]);
  if (g !== LB.imgGen) return;                                  // 그새 다음 사진으로 넘어감
  const bad = !img ? "사진" : !lab ? "라벨 마스크" : (it.has_pred && !pred) ? "예측 마스크" : "";
  if (bad) {
    $("#loadfail").hidden = false; $("#loadfail").textContent = `불러오기 실패 — ${bad}를 못 읽어 이 사진은 판정할 수 없습니다.`;
    say("불러오기 실패: " + it.stem, "err"); return;
  }
  const W = img.naturalWidth, H = img.naturalHeight;
  LB.layers = { img, W, H, label: tint(lab, W, H, [230, 0, 0]), pred: tint(pred, W, H, [0, 70, 255]) };
  $("#cap").textContent = it.stem;
  draw();
  LB.ready = true; setButtons();
}
function draw() {
  const L = LB.layers; if (!L) return;
  const c = $("#cv"); c.width = L.W; c.height = L.H;
  const x = c.getContext("2d"); x.drawImage(L.img, 0, 0);
  if ($("#show-label").checked && L.label) x.drawImage(L.label, 0, 0);
  if ($("#show-pred").checked && L.pred) x.drawImage(L.pred, 0, 0);
  c.dataset.stem = LB.shown;
}

async function send(act, body, okMsg) {
  if (LB.busy || LB.locked || !LB.st || !LB.st.ready) return;
  if (!LB.st.by) { say("위 «판정자» 칸에 이름을 먼저 적어 주세요.", "err"); $("#who").focus(); return; }
  LB.busy = true; setButtons();
  const g = ++LB.gen;
  try {
    const st = await api("/api/review/label/" + act, Object.assign({ fruit: LB.st.fruit, by: LB.st.by, ver: LB.st.ver, rid: newRid() }, body));
    if (g !== LB.gen) return;
    say(okMsg); LB.busy = false; show(st);
  } catch (e) {
    say((act === "undo" ? "되돌리기" : "저장") + " 실패: " + e.message, "err");
    LB.busy = false; if (g === LB.gen) await load();
  } finally { LB.busy = false; setButtons(); }
}
function judge(verdict) {
  if (!LB.cur || !LB.ready) return;
  send("judge", { stem: LB.cur.stem, value: verdict }, `저장: ${LB.cur.stem} → ${VERDICT_KO[verdict]}`);
}
function undo() {
  if (!LB.st || !LB.st.last_event) return;
  const e = LB.st.last_event;
  send("undo", { cancel: e.id }, "되돌림: " + e.target);
}

document.querySelectorAll("[data-verdict]").forEach((b) => { b.onclick = () => judge(b.dataset.verdict); });
$("#undo").onclick = undo;
$("#fix").addEventListener("change", (e) => {
  const k = e.target.dataset.fix; if (!k || !LB.st) return;
  send("fix", { stem: k, value: e.target.value, base: LB.st.mine_ev[k] }, `고침: ${k} → ${VERDICT_KO[e.target.value]}`);
});
$("#show-label").onchange = draw; $("#show-pred").onchange = draw;
$("#fruit").onchange = () => { try { localStorage.setItem("review.label.fruit", $("#fruit").value); } catch (e) { /* 개인 창 */ } $("#fruit").blur(); load(); };   // blur: 고른 뒤 바로 1~3 키가 먹게
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input:not([type=checkbox]), select, textarea")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undo(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "Backspace") { e.preventDefault(); undo(); return; }
  if (KEY_VERDICT[e.key] && !e.repeat) { e.preventDefault(); judge(KEY_VERDICT[e.key]); }
});
initWho(lock, load);
load();
