// 판정 화면 두 개가 함께 쓰는 작은 도구(판정자 이름·서버 요청·그림 로딩·내 판정 고치기 표) — 2026-09-28, W4 팀 목록 묶음 이름 추가
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function say(t, kind) { const m = $("#msg"); m.textContent = t; m.className = kind || ""; }
// 판정자 이름은 그림판 작업자 이름(localStorage «who»)과 같은 칸을 쓴다
function who() { return $("#who").value.trim(); }
// onLock: 이름을 고치기 시작하면 바로(판정·되돌리기 잠금), onChange: 이름이 정해지면(새 상태 받기)
function initWho(onLock, onChange) {
  try { $("#who").value = localStorage.getItem("who") || ""; } catch (e) { /* 개인 창 */ }
  $("#who").addEventListener("input", onLock);
  $("#who").addEventListener("change", () => { try { localStorage.setItem("who", who()); } catch (e) { /* 개인 창 */ } onChange(); });
}
async function api(url, body) {
  const r = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  let j = {};
  try { j = await r.json(); } catch (e) { /* JSON 아님 */ }
  if (!r.ok || j.ok === false) { const e = new Error(j.error || ("HTTP " + r.status)); e.status = r.status; throw e; }
  return j;
}
// 요청마다 붙이는 이름표 — 응답을 못 받아 다시 보내도 서버가 한 번만 적용한다
const newRid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
// 그림 한 장 불러오기 — 성공이면 그 Image, 실패면 null
const loadImg = (src) => new Promise((ok) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => ok(null); im.src = src; });
// 과일 고르기 칸 채우기 — 지난번 고른 과일을 기억한다(key = localStorage 이름)
const FRUIT_KO = { apple: "사과", blueberry: "블루베리", grape: "포도", peach: "복숭아" };
// 팀 목록 묶음 이름 «apple:박성문_공통» → «사과 · 박성문_공통»
function groupKo(g) { const [f, l] = String(g).split(":"); return (FRUIT_KO[f] || f) + (l ? " · " + l : ""); }
function fillFruits(fruits, key) {
  const sel = $("#fruit"), cur = sel.value || (() => { try { return localStorage.getItem(key); } catch (e) { return ""; } })();
  sel.innerHTML = fruits.map((f) => `<option value="${esc(f.fruit)}">${esc(groupKo(f.fruit))} (${f.n})</option>`).join("");
  if (fruits.some((f) => f.fruit === cur)) sel.value = cur;
  return sel.value;
}
// «내 판정 고치기» 표 — rows = [{target, rank, label}] (목록 순서), mine = {대상: 값}, names = {값: 이름}
function renderFix(rows, mine, names, disabled) {
  const opts = (v) => Object.entries(names).map(([k, n]) => `<option value="${k}"${k === v ? " selected" : ""}>${esc(n)}</option>`).join("");
  $("#fixn").textContent = rows.length;
  $("#fix tbody").innerHTML = rows.map((r) => `<tr><td>${r.rank}</td><td>${esc(r.label)}</td><td><select data-fix="${esc(r.target)}"${disabled ? " disabled" : ""}>${opts(mine[r.target])}</select></td></tr>`).join("")
    || '<tr><td colspan="3">아직 판정한 것이 없습니다.</td></tr>';
}
