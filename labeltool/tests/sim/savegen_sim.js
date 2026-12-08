/* 저장하는 1~2초 사이의 붓질이 «저장 안 됨» 깃발과 함께 사라지는가 — 진짜 코드를 떼어 내 돌린다.
   작성: 2026-12-02 (261202 s0-b · 근거 cycles/260921_편의/260921_Z3_교차검토.md §1-B)

   옛 툴(/old)의 저장 길 `doAction("fixed")`(counts.js)은 서버 답이 오면 `S.edDirty = false` 로 깃발을
   내렸다. 저장이 도는 동안 캔버스는 안 잠기므로, 그 사이 그은 붓질은 **저장 안 된 채로** 깃발이 꺼진다
   («*»·창 닫기 경고·임시 백업이 한꺼번에 조용해진다).
   고친 뒤: 저장을 시작할 때 «붓질 세대»(S.edGen)를 기억하고, 끝났을 때 그 사이 안 바뀌었을 때만 내린다.

   떼어 내는 것: counts.js 의 `async function doAction(action) {` 한 덩어리 +
                 state.js 의 «붓질 세대» 구간(있으면 — 고치기 전에는 없다).
*/
"use strict";
const src = require("./lib/load_bundle.js").simSource();

function fn(head) {
  const a = src.indexOf(head);
  if (a < 0) throw new Error("못 찾음: " + head);
  const b = src.indexOf("\n}\n", a);
  return src.slice(a, b + 3);
}
const DO = fn("async function doAction(action) {");
const GA = src.indexOf("/* 261202 s0-b 붓질 세대 시작 */");
const GB = src.indexOf("/* 261202 s0-b 붓질 세대 끝 */");
const GEN = (GA >= 0 && GB > GA) ? src.slice(GA, GB) : "";
console.log("떼어 낸 코드 doAction " + DO.split("\n").length + "줄 · 붓질 세대 " + (GEN ? GEN.split("\n").length + "줄" : "없음"));

let tests = 0, fails = 0;
const ok = (c, n, x) => { tests++; if (!c) { fails++; console.log("  [실패] " + n + (x ? "  " + x : "")); }
                          else console.log("  [통과] " + n + (x ? "  " + x : "")); };

function makeS() {
  const S = { fruit: "peach", stem: "a", W: 2, H: 2, ed: new Uint8Array(4), items: [], idx: -1, item: null };
  if (GEN) new Function("S", GEN)(S);
  S.edDirty = false;
  return S;
}

/* 서버 답을 사람이 직접 풀어 주는 가짜 post — 기다리는 사이에 붓질을 끼워 넣는다 */
async function run(paintDuring, action) {
  const S = makeS();
  S.edDirty = true;                                  // 칠해 두었다
  let release;
  const post = () => new Promise((res) => { release = res; });
  const el = { value: "", innerHTML: "" };
  const f = new Function("S", "post", "$", "flash", "who", "errMsg", "edToPngDataUrl", "confirmLeave",
    "confirmVerdict", "nextItem", "refreshCard", "escapeHtml", "statusKo", "UI", "alert",
    DO + "\nreturn doAction;");
  const doAction = f(S, post, () => el, () => {}, () => "t", (j, d) => d, () => "data:", () => true,
    async () => ({ ok: true }), () => {}, () => {}, (s) => s, (s) => s, {}, () => {});
  const p = doAction(action);
  await new Promise((r) => setImmediate(r));
  if (paintDuring) { S.ed[0] = 1; S.edDirty = true; }   // 저장이 도는 사이의 붓질(main.js mousemove 와 같은 일)
  release({ ok: true, status: { status: "fixed", by: "t", at: "x" }, wrote_mask: true });
  await p;
  return S;
}

(async () => {
  console.log("\n① 저장하는 사이에 붓질 → 깃발이 남아야 한다");
  let S = await run(true, "fixed");
  ok(S.edDirty === true, "«수정본 저장» 중 그은 붓질은 아직 저장 안 됨(edDirty 그대로)", "edDirty=" + S.edDirty);
  S = await run(true, "ai");
  ok(S.edDirty === true, "«AI 로 교체» 중 그은 붓질도 깃발이 남는다", "edDirty=" + S.edDirty);

  console.log("\n② (대조) 저장하는 사이 아무것도 안 했으면 깃발을 내린다 — 예전 동작 그대로");
  S = await run(false, "fixed");
  ok(S.edDirty === false, "그대로 저장했으면 깃발이 내려간다", "edDirty=" + S.edDirty);
  S = await run(false, "ai");
  ok(S.edDirty === false, "AI 로 교체도 마찬가지", "edDirty=" + S.edDirty);

  console.log(`\n${tests}개 중 ${tests - fails}개 통과, ${fails}개 실패`);
  process.exit(fails ? 1 : 0);
})();
