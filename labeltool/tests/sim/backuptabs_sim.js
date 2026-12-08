/* 탭이 여럿일 때 임시 백업(backup.js)이 서로를 지우거나 덮어쓰지 않는가 — 진짜 코드를 떼어 내 돌린다.
   작성: 2026-12-02 (261202 s0-c · 근거 cycles/260921_편의/260921_Z3_교차검토.md §1-A ·
                    탐침 tests/_sandbox/z3_tab_probe.js 를 시험으로 옮긴 것)

   고치기 전: 칸(localStorage 키)이 «backup_260921» 하나뿐이라
     · 사진을 안 연 탭(S.stem=null)의 1분 타이머가 옆 탭의 백업을 **지웠고**
     · 다른 사진을 칠하는 탭이 옆 탭의 백업을 **덮어썼다**.
   고친 뒤: 칸을 사진마다(과일+stem) 나누고, 사진을 안 연 탭은 아무 칸도 안 지운다.
            옛 칸(backup_260921)에 남은 백업도 그 사진을 열면 계속 되돌릴 수 있다.
*/
"use strict";
const src = require("./lib/load_bundle.js").simSource();

const HEAD = 'const KEY = "backup_260921";';
const TAIL = "setInterval(backupNow, EVERY);";
const a = src.indexOf(HEAD), b = src.indexOf(TAIL);
if (a < 0 || b < 0) throw new Error("backup.js 에서 구간을 못 찾음");
const CODE = src.slice(a, b);
console.log("떼어 낸 코드 " + CODE.split("\n").length + "줄 (backup.js)");

const LS = {
  d: {},
  getItem(k) { return k in this.d ? this.d[k] : null; },
  setItem(k, v) { this.d[k] = String(v); },
  removeItem(k) { delete this.d[k]; },
  key(i) { return Object.keys(this.d)[i] ?? null; },
  get length() { return Object.keys(this.d).length; }
};
const asked = [];
function makeTab(S) {
  const UI = { pushUndo() { S.edDirty = true; }, applyBits(bits) { S.ed = bits; }, bpush() { S.bDirty = true; },
               boxInfo() {}, repaintNum() {}, flash() {} };
  const fn = new Function("S", "UI", "flash", "localStorage", "confirm", "Uint8Array", "Uint16Array",
    CODE + "\nreturn { backupNow, read, drop, backupOffer };");
  return fn(S, UI, UI.flash, LS, (m) => { asked.push(m); return true; }, Uint8Array, Uint16Array);
}

let tests = 0, fails = 0;
const ok = (c, n, x) => { tests++; if (!c) { fails++; console.log("  [실패] " + n + (x ? "  " + x : "")); }
                          else console.log("  [통과] " + n + (x ? "  " + x : "")); };

const W = 40, H = 40;
const paint = (lo, hi) => { const u = new Uint8Array(W * H); u.fill(1, lo, hi); return u; };
const SA = { fruit: "peach", stem: "210629-t1-01", W, H, ed: paint(100, 900), edDirty: true,
             boxes: [], bDirty: false, inst: null, numDirty: false };
const SB = { fruit: "peach", stem: null, W: 0, H: 0, ed: null, edDirty: false, boxes: [], bDirty: false,
             inst: null, numDirty: false };
const SC = { fruit: "apple", stem: "apple-x", W, H, ed: paint(5, 50), edDirty: true,
             boxes: [], bDirty: false, inst: null, numDirty: false };
const A = makeTab(SA), B = makeTab(SB), C = makeTab(SC);

(async () => {
  console.log("\n① 탭 A(사진을 칠하는 중)가 백업을 적는다");
  ok(A.backupNow() > 0, "탭 A 가 적었다");

  console.log("\n② 탭 B(목록 화면, 사진 안 엶)의 1분 타이머");
  ok(B.backupNow() === 0, "탭 B 는 적을 것이 없다");
  const ra = A.read();
  ok(ra !== null && ra.stem === SA.stem, "그 뒤에도 탭 A 의 백업이 남아 있다", ra ? ra.stem : "null");

  console.log("\n③ 탭 C(다른 사진을 칠하는 중)가 백업을 적는다");
  ok(C.backupNow() > 0, "탭 C 가 적었다");
  const ra2 = A.read(), rc = C.read();
  ok(ra2 !== null && ra2.stem === SA.stem, "탭 A 의 백업이 덮어써지지 않았다", ra2 ? ra2.stem : "null");
  ok(rc !== null && rc.stem === SC.stem, "탭 C 는 제 백업을 읽는다", rc ? rc.stem : "null");

  console.log("\n④ 탭 A 가 저장해 깨끗해지면 제 칸만 지운다");
  SA.edDirty = false;
  ok(A.backupNow() === 0 && A.read() === null, "탭 A 의 칸은 지워졌다");
  ok(C.read() !== null, "탭 C 의 칸은 그대로");

  console.log("\n⑤ 옛 칸(backup_260921)에 남은 백업도 그 사진을 열면 되돌린다");
  for (const k of Object.keys(LS.d)) delete LS.d[k];
  const SL = { fruit: "peach", stem: "old-one", W: 2, H: 2, ed: new Uint8Array(4), edDirty: false,
               boxes: [], bDirty: false, inst: null, numDirty: false, bsel: 0, dirty: false };
  LS.d["backup_260921"] = JSON.stringify({ v: 1, fruit: "peach", stem: "old-one", W: 2, H: 2, at: Date.now(), ed: "1,4" });
  const L2 = makeTab(SL);
  const rl = L2.read();
  ok(rl !== null && rl.stem === "old-one", "옛 칸의 백업을 읽는다", rl ? rl.stem : "null");
  ok(makeTab({ ...SB }).backupNow() === 0 && LS.getItem("backup_260921") !== null,
     "사진을 안 연 탭은 옛 칸도 지우지 않는다");
  asked.length = 0;
  const done = await L2.backupOffer(null);
  ok(done === true && asked.length === 1 && SL.ed[0] === 1, "옛 칸 백업을 «되돌릴까요» 로 묻고 되돌린다");
  const SD = { fruit: "peach", stem: "other", W: 2, H: 2, ed: new Uint8Array(4), edDirty: false,
               boxes: [], bDirty: false, inst: null, numDirty: false };
  LS.d["backup_260921"] = JSON.stringify({ v: 1, fruit: "peach", stem: "old-one", W: 2, H: 2, at: Date.now(), ed: "1,4" });
  ok(makeTab(SD).backupNow() === 0 && LS.getItem("backup_260921") !== null,
     "다른 사진을 연(깨끗한) 탭은 남의 옛 칸을 지우지 않는다");

  console.log(`\n${tests}개 중 ${tests - fails}개 통과, ${fails}개 실패`);
  process.exit(fails ? 1 : 0);
})();
