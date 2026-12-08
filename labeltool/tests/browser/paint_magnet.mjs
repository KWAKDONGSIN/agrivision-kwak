// 그림판 «자동 올가미(M)» 실제 브라우저 시험 — 열매 하나를 둘러 클릭해 색 경계에 붙는지·되돌리기·취소를 본다 (작성: 2026-09-30)
// 쓰는 법: 모래상자 서버를 띄운 뒤  node tests/browser/paint_magnet.mjs <base_url> <firefox|chromium> <out_dir>   (5111 금지)
import fs from "node:fs";
import path from "node:path";
import { chromium, firefox } from "/home/kds0206/.local/share/playwright-runtime/node_modules/playwright/index.mjs";
const [BASE, BR = "firefox", OUT = "."] = process.argv.slice(2);
if (!BASE || /:5111\b/.test(BASE)) { console.error("모래상자 주소를 주세요(5111 금지)"); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });
let fail = 0; const errors = [];
const ok = (n, c, d = "") => { if (!c) fail++; console.log((c ? "PASS " : "FAIL ") + n + (d ? "  " + d : "")); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b = await (BR === "chromium" ? chromium : firefox).launch();
const page = await (await b.newContext({ viewport: { width: 1366, height: 768 } })).newPage();
page.on("pageerror", (e) => errors.push(e.message));
page.on("dialog", (d) => d.accept("시험봇"));
const ev = (e) => page.evaluate((x) => window.eval(x), e);
const scr = (x, y) => ev(`(()=>{const r=stage.getBoundingClientRect();return [r.left+S.ox+(${x}+0.5)*S.z, r.top+S.oy+(${y}+0.5)*S.z]})()`);
try {
  await page.goto(BASE + "/"); await page.evaluate(() => localStorage.setItem("who", "시험봇")); await page.goto(BASE + "/");
  await page.waitForFunction(() => window.eval("S.L && S.stem"), null, { timeout: 30000 });
  await page.selectOption("#fruit", "peach"); await sleep(300);
  await page.waitForFunction(() => window.eval("S.fruit==='peach' && S.L"), null, { timeout: 30000 }); await sleep(1500);
  ok("자동 올가미 단추가 있다", await ev("!!document.querySelector('[data-tool=magnet]')"));
  await page.keyboard.press("m"); await sleep(150);
  ok("M 키 = 자동 올가미", (await ev("S.tool")) === "magnet");
  // 지름 30~80 화소쯤의 열매 하나를 고른다(번호 v, 덩어리 하나)
  const blob = await ev(`(()=>{const W=S.W,H=S.H,L=S.L,cnt=new Map(),bb=new Map();
    for(let y=0;y<H;y++)for(let x=0;x<W;x++){const v=L[y*W+x];if(!v||v===HOLE)continue;cnt.set(v,(cnt.get(v)||0)+1);let q=bb.get(v);if(!q)bb.set(v,q=[x,y,x,y]);q[0]=Math.min(q[0],x);q[1]=Math.min(q[1],y);q[2]=Math.max(q[2],x);q[3]=Math.max(q[3],y)}
    let best=null;for(const [v,n] of cnt){const q=bb.get(v),w=q[2]-q[0]+1,h=q[3]-q[1]+1;if(n>1500&&n<25000&&Math.abs(w-h)<0.5*Math.max(w,h)&&n>0.55*w*h){best={v,n,q};break}}return best})()`);
  ok("시험할 열매 찾음", !!blob, JSON.stringify(blob));
  const [x0, y0, x1, y1] = blob.q, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  // 화면에 다 들어오게 열매 둘레를 확대해서 본다
  await ev(`(()=>{S.z=Math.min(stage.clientWidth/${(x1 - x0) * 2.2},stage.clientHeight/${(y1 - y0) * 2.2});S.ox=stage.clientWidth/2-${cx}*S.z;S.oy=stage.clientHeight/2-${cy}*S.z;drawHud&&drawHud();paintRect&&0})()`);
  await sleep(200);
  // 열매 둘레 10점(경계에서 바깥으로 3 화소)
  const pts = await ev(`(()=>{const out=[],W=S.W,H=S.H,L=S.L;for(let k=0;k<10;k++){const a=k/10*2*Math.PI,dx=Math.cos(a),dy=Math.sin(a);let r=0;for(let t=0;t<400;t++){const x=Math.round(${cx}+dx*t),y=Math.round(${cy}+dy*t);if(x<0||y<0||x>=W||y>=H)break;if(L[y*W+x]===${blob.v})r=t}out.push([Math.round(${cx}+dx*(r+3)),Math.round(${cy}+dy*(r+3))])}return out})()`);
  const before = await ev("Array.from(S.L)");
  // 오른쪽 클릭으로 시작 = 안을 지운다. 점을 차례로 누르고 처음 점 근처를 다시 눌러 닫는다.
  const p0 = await scr(...pts[0]); await page.mouse.click(p0[0], p0[1], { button: "right" }); await sleep(120);
  for (const p of pts.slice(1)) { const s = await scr(...p); await page.mouse.move(s[0] - 4, s[1] - 4); await sleep(60); await page.mouse.click(s[0], s[1]); await sleep(150); }
  ok("점 찍는 동안 선 그리는 중(lassoPts)", (await ev("lassoPts && lassoPts.length")) > 10, "점 수 " + (await ev("lassoPts&&lassoPts.length")));
  await page.screenshot({ path: path.join(OUT, `${BR}_magnet_drawing.png`) });
  await page.mouse.click(p0[0] + 2, p0[1] + 1); await sleep(600);
  ok("닫으면 그리는 중 상태가 끝남", (await ev("mag")) === null);
  const after = await ev("Array.from(S.L)");
  let inBlob = 0, gone = 0, outChanged = 0;
  for (let i = 0; i < before.length; i++) { const inb = before[i] === blob.v; if (inb) { inBlob++; if (after[i] === 0) gone++; } else if (after[i] !== before[i]) outChanged++; }
  ok("열매의 85% 이상이 지워짐", gone / inBlob > 0.85, `${(100 * gone / inBlob).toFixed(1)}% (${gone}/${inBlob})`);
  ok("열매 밖에서 바뀐 화소가 열매 넓이의 25% 미만", outChanged / inBlob < 0.25, `${(100 * outChanged / inBlob).toFixed(1)}%`);
  await page.screenshot({ path: path.join(OUT, `${BR}_magnet_done.png`) });
  await page.keyboard.press("Control+z"); await sleep(300);
  const undone = await ev("Array.from(S.L)"); let diff = 0; for (let i = 0; i < before.length; i++) if (undone[i] !== before[i]) diff++;
  ok("Ctrl+Z 로 원래대로", diff === 0, "다른 화소 " + diff);
  // Esc 취소·Backspace
  const s1 = await scr(...pts[0]), s2 = await scr(...pts[3]);
  await page.mouse.click(s1[0], s1[1]); await sleep(100); await page.mouse.click(s2[0], s2[1]); await sleep(300);
  ok("두 점 찍음", (await ev("mag && mag.anchors.length")) === 2);
  await page.keyboard.press("Backspace"); await sleep(120);
  ok("Backspace = 마지막 점 취소", (await ev("mag && mag.anchors.length")) === 1);
  await page.keyboard.press("Escape"); await sleep(120);
  ok("Esc = 전부 취소", (await ev("mag")) === null && (await ev("lassoPts")) === null);
  ok("페이지 오류 없음", errors.length === 0, errors.join(" | ").slice(0, 200));
} catch (e) { fail++; console.log("FAIL 예외 " + e.message); }
await b.close();
console.log(fail ? `== ${fail}개 실패 ==` : "== 전부 통과 =="); process.exit(fail ? 1 : 0);
