// 중복 판정 화면 동작 — 거리 가까운 쌍부터 한 쌍씩 4등급 판정 · Different 20연속 멈춤 · 되돌리기 · 고치기 (2026-09-28)
// 판정·되돌리기는 서버에서 받은 상태의 판정자·과일·버전·사건 id 로만 보낸다. 이름·과일을 바꾸는 동안과 사진 로딩 중엔 잠근다.
// W4(2026-09-28): «쌍 출처» — dup = 시험↔학습 Barz 후보, team = 팀 목록(박성문 사과, 같은 셋 안). 주소 ?set=team 으로도 연다.
const SRC_OK = { dup: 1, team: 1 };
const D = { st: null, cur: null, busy: false, gen: 0, imgGen: 0, ready: false, locked: true, shown: "", kind: initKind() };
function initKind() {
  const q = new URLSearchParams(location.search).get("set");
  if (SRC_OK[q]) return q;
  try { const v = localStorage.getItem("review.dup.src"); if (SRC_OK[v]) return v; } catch (e) { /* 개인 창 */ }
  return "dup";
}
const TEAM = () => D.kind === "team";
const fruitKey = () => `review.${D.kind}.fruit`;
const SIDE = { dup: ["test", "train"], team: ["a", "b"] };
// 판정 전 숫자 가리기(팀 목록) — 기본 가림. Barz 는 사람이 사진만 보고 등급을 매긴다
function hideNum() { return $("#hidenum").checked; }
const num = (v, k) => (v === null || v === undefined || v === "" ? "-" : (k ? Number(v).toFixed(k) : String(v)));
const nums = (p) => `거리 ${num(p.distance, 4)} · embed_cos ${num(p.embed_cos)} · AKAZE 매칭 ${num(p.ak_n_match)} · 프레임 차 ${num(p.frame_gap)}`;
const teamLine = (p) => `목록 ${p.list_name} · 팀 제안: 왼쪽(${p.a_stem}) 빼기 · 팀원 기존 판정: ${p.team_verdict || "(없음)"}`;
const GRADE_KO = { exact: "Exact Duplicate", near: "Near-Duplicate", similar: "Very Similar", different: "Different" };
const KEY_GRADE = { 1: "exact", 2: "near", 3: "similar", 4: "different" };

function setButtons() {
  const can = !!(D.cur && D.ready && !D.locked && !D.busy);
  document.querySelectorAll("[data-grade]").forEach((b) => { b.disabled = !can; });
  $("#undo").disabled = !(D.st && D.st.ready && D.st.last_event && !D.locked && !D.busy);
  document.querySelectorAll("[data-fix]").forEach((s) => { s.disabled = D.locked || D.busy; });
}
function lock() { D.locked = true; setButtons(); }

async function load() {
  lock();
  const fruit = $("#fruit").value || "", by = who();
  const g = ++D.gen;                     // 늦게 온 옛 응답(다른 과일·이름)이 새 화면을 덮지 않게
  try { const st = await api(`/api/review/${D.kind}/state?fruit=${encodeURIComponent(fruit)}&by=${encodeURIComponent(by)}`); if (g === D.gen) show(st); }
  catch (e) { if (g === D.gen) say("불러오기 실패: " + e.message, "err"); }
}

function clearPair() {
  D.ready = false; D.shown = "";
  ["#img-test", "#img-train"].forEach((s) => { $(s).removeAttribute("src"); });
  $("#cap-test").textContent = ""; $("#cap-train").textContent = "";
}

function show(st) {
  if (st.kind !== D.kind) return load();                      // 그새 쌍 출처가 바뀜
  if (st.ready && !st.fruit && st.fruits.length) {           // 처음: 과일 칸을 채운 뒤 그 과일로 다시 받는다
    fillFruits(st.fruits, fruitKey()); return load();
  }
  D.st = st;
  $("#notready").hidden = st.ready;
  if (!st.ready) {
    $("#notready").textContent = "준비 중 — 판정할 쌍 목록(" + st.source + ")이 아직 없습니다. 실험이 끝나면 이 화면에 나옵니다.";
    ["#card", "#stop", "#done", "#revealed"].forEach((s) => { $(s).hidden = true; }); $("#prog").textContent = ""; $("#run").textContent = "";
    D.cur = null; clearPair(); D.locked = false; setButtons();
    return;
  }
  fillFruits(st.fruits, fruitKey());
  if (st.fruit !== $("#fruit").value || st.by !== who()) return load();     // 그새 이름·과일이 바뀜
  const n = st.pairs.length, mine = st.mine, nDone = Object.keys(mine).length;
  $("#prog").textContent = `진행 ${nDone}/${n}`;
  $("#run").textContent = `Different 연속 ${st.run_different}/${st.stop_run}`;
  $("#ver").textContent = "자료 " + st.ver;
  $("#stop").hidden = !st.stopped;
  if (st.stopped) $("#stop").textContent = `Different 가 ${st.stop_run}개 연속 — Barz & Denzler 2020 규칙대로 이 ${TEAM() ? "목록" : "과일"}(${groupKo(st.fruit)}) 판정을 멈춥니다. 남은 ${n - nDone}쌍은 판정하지 않습니다. 잘못 누른 것이면 «되돌리기».`;
  const i = st.next_key == null ? -1 : st.pairs.findIndex((p) => p.key === st.next_key);
  D.cur = i < 0 ? null : st.pairs[i];
  $("#done").hidden = !(!st.stopped && i < 0 && n);
  if (!st.stopped && i < 0 && n) $("#done").textContent = `이 ${TEAM() ? "목록" : "과일"}의 ${n}쌍을 모두 판정했습니다.`;
  $("#card").hidden = !D.cur;
  // 판정한 쌍은 숫자 공개(팀 목록)
  renderFix(st.pairs.map((p, k) => ({ target: p.key, rank: k + 1, label: TEAM() ? `${p.a_stem} ↔ ${p.b_stem} · ${nums(p)} · 팀 판정 ${p.team_verdict || "-"}` : p.test_stem + " ↔ " + p.train_stem })).filter((r) => r.target in mine), mine, GRADE_KO, false);
  const le = st.last_event, lp = TEAM() && le && st.pairs.find((p) => p.key === le.target);
  $("#revealed").hidden = !lp;
  if (lp) $("#revealed").textContent = `방금 판정한 쌍(숫자 공개): ${lp.a_stem} ↔ ${lp.b_stem} · 내 등급 ${GRADE_KO[mine[lp.key]] || "-"} · ${nums(lp)} · ${teamLine(lp)}`;
  D.locked = false;
  if (!who()) say("위 «판정자» 칸에 이름을 먼저 적어 주세요.", "err");
  if (!D.cur) { clearPair(); setButtons(); return; }
  const p = D.cur;
  if (TEAM()) {
    $("#pinfo").textContent = `${i + 1}번째 쌍 (거리 가까운 순) · ` + (hideNum() ? "숫자 가림(판정 뒤 공개)" : nums(p)) + (p.n_rows > 1 ? ` · 같은 쌍 줄 ${p.n_rows}개 중 거리 최소` : "");
    $("#teaminfo").textContent = teamLine(p);
  } else {
    $("#pinfo").textContent = `${i + 1}번째 쌍 (거리 가까운 순) · 거리 ${p.distance == null ? "(없음)" : p.distance.toFixed(4)} · 회전 ${p.rotation} · 모델 ${p.model_run}` + (p.n_rows > 1 ? ` · 이 시험 사진 줄 ${p.n_rows}개 중 거리 최소` : "");
  }
  $("#teaminfo").hidden = !TEAM();
  if (D.shown !== p.key) loadPair(st.fruit, p);            // 대상이 바뀌면 이전 그림부터 지운다
  setButtons();
}

// 두 사진이 다 뜬 뒤에만 단추를 켠다. 하나라도 실패면 «불러오기 실패» 로 판정을 막는다
async function loadPair(fruit, p) {
  clearPair(); D.shown = p.key; $("#loadfail").hidden = true; setButtons();
  const g = ++D.imgGen, q = `fruit=${encodeURIComponent(fruit)}&key=${encodeURIComponent(p.key)}&v=${D.st.ver}`;   // v: 자료가 바뀌면 캐시도 새로
  const [s1, s2] = SIDE[D.kind], base = `/api/review/${D.kind}/img?${q}&side=`;
  const ut = base + s1, ur = base + s2;
  const [a, b] = await Promise.all([loadImg(ut), loadImg(ur)]);
  if (g !== D.imgGen) return;                                  // 그새 다른 쌍으로 넘어감
  const names = TEAM() ? ["왼쪽", "오른쪽"] : ["시험", "학습"];
  if (!a || !b) {
    $("#loadfail").hidden = false; $("#loadfail").textContent = "불러오기 실패 — " + (!a ? names[0] : names[1]) + " 사진을 못 읽어 이 쌍은 판정할 수 없습니다.";
    say("불러오기 실패: " + p.key, "err"); return;
  }
  $("#img-test").src = ut; $("#img-train").src = ur;          // 방금 받은 것이라 캐시에서 바로 뜬다
  $("#cap-test").textContent = TEAM() ? "왼쪽 · 팀이 빼자고 한 사진 · " + p.a_stem : "시험 사진 · " + p.test_stem;
  $("#cap-train").textContent = TEAM() ? "오른쪽 · 팀이 남기자고 한 사진 · " + p.b_stem : "학습 사진 · " + p.train_stem;
  D.ready = true; setButtons();
}

async function send(act, body, okMsg) {
  if (D.busy || D.locked || !D.st || !D.st.ready) return;
  if (!D.st.by) { say("위 «판정자» 칸에 이름을 먼저 적어 주세요.", "err"); $("#who").focus(); return; }
  D.busy = true; setButtons();
  const g = ++D.gen;
  try {
    const st = await api(`/api/review/${D.kind}/` + act, Object.assign({ fruit: D.st.fruit, by: D.st.by, ver: D.st.ver, rid: newRid() }, body));
    if (g !== D.gen) return;
    say(okMsg); D.busy = false; show(st);
  } catch (e) {
    say((act === "undo" ? "되돌리기" : "저장") + " 실패: " + e.message, "err");
    D.busy = false; if (g === D.gen) await load();
  } finally { D.busy = false; setButtons(); }
}
function judge(grade) {
  if (!D.cur || !D.ready) return;
  send("judge", { key: D.cur.key, value: grade }, `저장: ${D.cur.key} → ${GRADE_KO[grade]}`);
}
function undo() {
  if (!D.st || !D.st.last_event) return;
  const e = D.st.last_event;
  send("undo", { cancel: e.id }, "되돌림: " + e.target);
}

document.querySelectorAll("[data-grade]").forEach((b) => { b.onclick = () => judge(b.dataset.grade); });
$("#undo").onclick = undo;
$("#fix").addEventListener("change", (e) => {
  const k = e.target.dataset.fix; if (!k || !D.st) return;
  send("fix", { key: k, value: e.target.value, base: D.st.mine_ev[k] }, `고침: ${k} → ${GRADE_KO[e.target.value]}`);
});
$("#fruit").onchange = () => { try { localStorage.setItem(fruitKey(), $("#fruit").value); } catch (e) { /* 개인 창 */ } $("#fruit").blur(); load(); };   // blur: 고른 뒤 바로 1~4 키가 먹게
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, select, textarea")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undo(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "Backspace") { e.preventDefault(); undo(); return; }
  if (KEY_GRADE[e.key] && !e.repeat) { e.preventDefault(); judge(KEY_GRADE[e.key]); }
});
// 쌍 출처 바꾸기 — 과일 칸을 비우고(그 출처가 기억한 묶음으로) 새로 받는다
function applyKind() {
  $("#src").value = D.kind;
  $("#srctitle").textContent = TEAM() ? "팀 목록 쌍(박성문 사과, 같은 셋 안)" : "시험 사진과 가장 가까운 학습 사진";
  $("#fruitlabel").textContent = TEAM() ? "과일·목록" : "과일";
  $("#hidebox").hidden = !TEAM();
  $("#sumlink").href = `/api/review/${D.kind}/summary.csv`;
  document.title = TEAM() ? "중복 판정 — 팀 목록" : "중복 판정";
}
$("#src").onchange = () => {
  D.kind = SRC_OK[$("#src").value] ? $("#src").value : "dup";
  try { localStorage.setItem("review.dup.src", D.kind); } catch (e) { /* 개인 창 */ }
  const u = new URL(location.href); if (TEAM()) u.searchParams.set("set", "team"); else u.searchParams.delete("set");
  history.replaceState(null, "", u);
  $("#src").blur(); $("#fruit").innerHTML = ""; D.cur = null; clearPair(); $("#card").hidden = true; applyKind(); load();
};
try { $("#hidenum").checked = localStorage.getItem("review.team.hidenum") !== "0"; } catch (e) { /* 개인 창 */ }
$("#hidenum").onchange = () => { try { localStorage.setItem("review.team.hidenum", $("#hidenum").checked ? "1" : "0"); } catch (e) { /* 개인 창 */ } $("#hidenum").blur(); if (D.st && D.st.ready) show(D.st); };
applyKind();
initWho(lock, load);
load();
