/* 그림판 «의심 열매만 보기»(261202 s7) — paint.js 의 진짜 함수를 떼어 내 가짜 화면에서 돌린다.
   작성: 2026-12-02

   무엇을 못박나
     A. 신뢰도 정보가 없으면 단추는 «신뢰도 정보 없음» 으로 꺼져 있고 ◀ ▶·기준 칸은 숨는다.
     B. 초벌을 «전부 바꾸기» 로 불러오면 초벌 번호 = 화면 번호로 신뢰도를 잇는다.
        «빠진 열매만 더하기» 면 초벌 번호 → 새 번호(map)로 잇는다.
     C. 기준(기본 0.5, 화면에서 바꿈)보다 낮은 열매만, 신뢰도 낮은 순으로. 지운 열매(화소 0)는 건너뛴다.
     D. 신뢰도 파일이 없으면(404) 꺼진 채로. 조건표가 suspect_only 면 불러오자마자 켠다.
*/
"use strict";
const fs = require("fs");
const path = require("path");
const P = require("../lib/paths.js");
const src = fs.readFileSync(path.join(P.STATIC, "paint", "paint.js"), "utf8");

function fn(head) {
  const a = src.indexOf(head);
  if (a < 0) throw new Error("못 찾음: " + head);
  const b = src.indexOf("\n}\n", a);
  return src.slice(a, b + 3);
}
const CODE = ["function susThr()", "function confSuspects()", "function renderSus()", "async function loadConf("]
  .map(fn).join("\n");
console.log("떼어 낸 코드 " + CODE.split("\n").length + "줄 (paint.js — 의심 열매만 보기)");

let tests = 0, fails = 0;
const ok = (c, n, x) => { tests++; if (!c) { fails++; console.log("  [실패] " + n + (x ? "  " + x : "")); }
                          else console.log("  [통과] " + n + (x ? "  " + x : "")); };

function el(extra) {
  return Object.assign({ disabled: false, hidden: false, textContent: "", value: "",
    _cls: new Set(), _attr: {},
    classList: { toggle(c, on) { on ? this.o._cls.add(c) : this.o._cls.delete(c); } },
    setAttribute(k, v) { this._attr[k] = v; } }, extra);
}
function makeWorld(answer) {
  const E = { "#sus-on": el(), "#sus-prev": el(), "#sus-next": el(), "#sus-thr-lbl": el(), "#sus-thr": el({ value: "0.5" }) };
  for (const k in E) E[k].classList.o = E[k];
  const S = { fruit: "peach", stem: "p1", L: new Uint16Array(4), conf: null, susOn: false, item: {} };
  const CN = new Uint32Array(65536);
  const W = { S, E, CN, toggled: 0 };
  const getJSON = async () => { if (answer instanceof Error) throw answer; return answer; };
  const f = new Function("S", "$", "CN", "HOLE", "getJSON", "stale", "susToggle", "drawHud", "say",
    CODE + "\nreturn { susThr, confSuspects, renderSus, loadConf };");
  W.X = f(S, (q) => E[q], CN, 65535, getJSON, () => false, () => { W.toggled++; S.susOn = true; }, () => {}, () => {});
  return W;
}

(async () => {
  console.log("\nA. 신뢰도 정보가 없을 때");
  let W = makeWorld(null);
  W.X.renderSus();
  ok(W.E["#sus-on"].disabled === true && W.E["#sus-on"].textContent === "신뢰도 정보 없음", "단추가 «신뢰도 정보 없음» 으로 꺼져 있다", W.E["#sus-on"].textContent);
  ok(W.E["#sus-prev"].hidden && W.E["#sus-next"].hidden && W.E["#sus-thr-lbl"].hidden, "◀ ▶·기준 칸은 숨는다");

  console.log("\nB·C. «전부 바꾸기» 로 초벌을 불러왔을 때");
  W = makeWorld({ v: 1, conf: { "1": 0.9, "2": 0.3, "3": 0.45, "4": 0.1 } });
  for (const v of [1, 2, 3, 4]) W.CN[v] = 50;
  await W.X.loadConf(0, "draft_v3", false, null);
  ok(W.S.conf && W.S.conf.size === 4, "신뢰도 4개를 화면 번호에 이었다", W.S.conf && W.S.conf.size);
  ok(W.E["#sus-on"].disabled === false && W.E["#sus-on"].textContent.indexOf("의심 열매만 보기") >= 0, "단추가 켜진다", W.E["#sus-on"].textContent);
  let L = W.X.confSuspects().map((o) => o.v).join(",");
  ok(L === "4,2,3", "기준 0.5 미만만, 신뢰도 낮은 순(4·2·3)", L);
  W.E["#sus-thr"].value = "0.35";
  L = W.X.confSuspects().map((o) => o.v).join(",");
  ok(L === "4,2", "기준을 0.35 로 바꾸면 4·2 만", L);
  W.E["#sus-thr"].value = "abc";
  ok(W.X.susThr() === 0.5, "기준 칸이 이상하면 0.5");
  W.CN[4] = 0;
  L = W.X.confSuspects().map((o) => o.v).join(",");
  ok(L === "2,3", "지운 열매(화소 0)는 건너뛴다", L);

  console.log("\nB. «빠진 열매만 더하기» — 초벌 번호 → 새 번호");
  W = makeWorld({ v: 1, conf: { "1": 0.2, "2": 0.8, "5": 0.1 } });
  const map = new Uint16Array(65536); map[1] = 11; map[2] = 12;     // 5번은 겹쳐서 안 더해짐(map 0)
  W.CN[11] = W.CN[12] = 30;
  await W.X.loadConf(0, "draft", true, map);
  ok(W.S.conf && W.S.conf.get(11) === 0.2 && W.S.conf.get(12) === 0.8 && W.S.conf.size === 2, "더한 열매만 새 번호로 이었다", W.S.conf && [...W.S.conf].join(" "));
  ok(W.X.confSuspects().map((o) => o.v).join(",") === "11", "의심 = 11번(0.2)");

  console.log("\nD. 신뢰도 파일이 없을 때 · 조건표가 suspect_only 일 때");
  W = makeWorld(new Error("신뢰도 정보 없음"));
  await W.X.loadConf(0, "draft_v3", false, null);
  ok(W.S.conf === null && W.E["#sus-on"].disabled === true && W.E["#sus-on"].textContent === "신뢰도 정보 없음", "404 면 꺼진 채 «신뢰도 정보 없음»");
  W = makeWorld({ v: 1, conf: { "1": 0.2 } });
  W.S.item = { review_mode: "suspect_only" };
  W.CN[1] = 10;
  await W.X.loadConf(0, "draft_v3", false, null);
  ok(W.toggled === 1 && W.S.susOn === true, "조건표 suspect_only → 바로 켠다");
  W = makeWorld({ v: 1, conf: { "1": 0.2 } });
  W.S.item = { review_mode: "full" };
  await W.X.loadConf(0, "draft_v3", false, null);
  ok(W.toggled === 0 && !W.S.susOn, "조건표 full 이면 켜지 않는다(사람이 누를 때만)");

  console.log(`\n${tests}개 중 ${tests - fails}개 통과, ${fails}개 실패`);
  process.exit(fails ? 1 : 0);
})();
