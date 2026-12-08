// 그림판 조작감(끌기·확대·붓질)을 실제 브라우저에서 프레임 간격·처리 ms 로 재는 스크립트 (작성: 2026-09-28, T01)
// 쓰는 법(모래상자 서버 전용, 5111 금지): node tests/browser/feel_paint.mjs <base_url> <firefox|chromium> <out_dir>
// 결과: <out_dir>/<browser>_feel.json. 저장은 하지 않는다(칠한 것은 모래상자 메모리에만 남고 버려진다).
// 시간 재는 입력은 페이지 안에서 8ms(125Hz 마우스)·33ms(키 반복) 간격으로 보낸다 — 밖에서 보내면 왕복 지연이 섞이기 때문.
// 브라우저 기본 동작(가운데 버튼·스페이스) 확인만 Playwright 의 진짜 입력을 쓴다.
import fs from "node:fs";
import path from "node:path";
import { chromium, firefox } from "/home/kds0206/.local/share/playwright-runtime/node_modules/playwright/index.mjs";

const [BASE, BR = "chromium", OUT = "."] = process.argv.slice(2);
if (!BASE || /:5111\b/.test(BASE)) { console.error("모래상자 주소를 주세요(5111 금지)"); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b = await (BR === "chromium" ? chromium : firefox).launch();
const ctx = await b.newContext({ viewport: { width: 1366, height: 768 } });
await ctx.addInitScript(() => localStorage.setItem("who", "조작감봇"));
const page = await ctx.newPage();
const res = { browser: BR, at: new Date().toISOString(), errors: [] };
page.on("pageerror", (e) => res.errors.push("pageerror: " + e.message));
page.on("dialog", (d) => d.dismiss());
const ev = (e) => page.evaluate((x) => window.eval(x), e);

// 페이지 안 도구: 프레임 기록기 · applyView/drawHud 호출 수 · 합성 입력 재생기
const TOOLS = `(() => {
  const R = window.__R = { on: false, frames: [], av: 0, hud: 0, avMs: 0, hudMs: 0 };
  const oAV = window.applyView, oHud = window.drawHud;
  window.applyView = function () { const t = performance.now(); oAV(); R.av++; R.avMs += performance.now() - t; };
  window.drawHud = function () { const t = performance.now(); oHud(); R.hud++; R.hudMs += performance.now() - t; };
  (function loop(t) { if (R.on) R.frames.push([t, S.z, S.ox, S.oy, R.av, R.hud]); requestAnimationFrame(loop); })(performance.now());
  const st = document.querySelector('#stage');
  const pt = (x, y) => { const r = st.getBoundingClientRect(); return { clientX: r.left + x, clientY: r.top + y }; };
  const mev = (type, x, y, o = {}) => { const e = new MouseEvent(type, { bubbles: true, cancelable: true, view: window, ...pt(x, y), ...o });
    const t0 = performance.now(); (o.target || st).dispatchEvent(e); return performance.now() - t0; };
  const kev = (type, key) => { const t0 = performance.now(); document.body.dispatchEvent(new KeyboardEvent(type, { key, bubbles: true, cancelable: true })); return performance.now() - t0; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const raf = () => new Promise((r) => requestAnimationFrame(r));
  // 늦어져도 한 번씩은 브라우저에 차례를 넘긴다(안 넘기면 프레임이 아예 안 그려져 측정이 망가짐)
  const mc = new MessageChannel(); let mcr = null; mc.port1.onmessage = () => { const f = mcr; mcr = null; f && f(); };
  const yieldTask = () => new Promise((r) => { mcr = r; mc.port2.postMessage(0); });
  // steps: [{at: ms, fn}] 을 제 시각에 실행하고, 끝난 뒤 settle ms 더 프레임을 모은다
  window.__play = async (steps, settle = 400) => {
    R.frames = []; R.av = 0; R.hud = 0; R.avMs = 0; R.hudMs = 0; R.on = true;
    const log = []; const t0 = performance.now();
    for (const s of steps) {
      const due = t0 + s.at; await yieldTask(); while (performance.now() < due - 1) await wait(Math.max(0, due - performance.now() - 1));
      const at = performance.now(); const ms = s.fn(); log.push([at, ms, S.z, S.ox, S.oy]);
    }
    await wait(settle); await raf(); R.on = false;
    return { t0, log, frames: R.frames, av: R.av, hud: R.hud, avMs: R.avMs, hudMs: R.hudMs };
  };
  const wev = (x, y, dy) => { const t0 = performance.now(); st.dispatchEvent(new WheelEvent('wheel', { bubbles: true, cancelable: true, view: window, ...pt(x, y), deltaY: dy, deltaMode: 0 })); return performance.now() - t0; };
  window.__mev = mev; window.__kev = kev; window.__wev = wev;
})()`;

// 프레임 간격 요약: 중앙값·p95·최대·25ms 넘은 프레임 수
function gaps(fr) {
  const g = []; for (let i = 1; i < fr.length; i++) g.push(fr[i][0] - fr[i - 1][0]);
  const s = [...g].sort((a, b) => a - b), q = (p) => s.length ? +s[Math.min(s.length - 1, Math.floor(s.length * p))].toFixed(1) : null;
  return { frames: fr.length, gap_med: q(0.5), gap_p95: q(0.95), gap_max: q(1), over25: g.filter((x) => x > 25).length };
}
const r1 = (x) => Math.round(x * 10) / 10;
const handler = (log) => { const a = log.map((l) => l[1]).sort((x, y) => x - y); return { n: a.length, med: r1(a[a.length >> 1]), p95: r1(a[Math.floor(a.length * 0.95)]), max: r1(a[a.length - 1]) }; };
// 한 프레임에 applyView 가 몇 번 불렸나(1 보다 크면 그만큼 헛일)
const perFrame = (fr) => { const d = []; for (let i = 1; i < fr.length; i++) d.push(fr[i][4] - fr[i - 1][4]); const act = d.filter((x) => x > 0); return { frames_with_update: act.length, max_calls_per_frame: Math.max(0, ...d), mean_calls_when_update: act.length ? r1(act.reduce((a, b) => a + b, 0) / act.length) : 0 }; };
// 입력 → 그 입력이 반영된 다음 프레임까지(ms)
const toFrame = (log, fr) => { const a = log.map((l) => { const f = fr.find((x) => x[0] >= l[0]); return f ? f[0] - l[0] : null; }).filter((x) => x !== null).sort((x, y) => x - y); return { med: r1(a[a.length >> 1]), max: r1(a[a.length - 1]) }; };
// 확대 애니메이션: 마지막 입력부터 목표의 99% 에 닿을 때까지 · 프레임마다 log(z) 변화량의 들쭉날쭉(변동계수)
function zoomAnim(out, fromIdx = 0) {
  const fr = out.frames.slice(fromIdx), zEnd = fr[fr.length - 1][1], lastIn = out.log[out.log.length - 1][0];
  const lz0 = Math.log(out.log[0][2]), lzE = Math.log(zEnd);
  const settle = fr.find((f) => f[0] >= lastIn && Math.abs(Math.log(f[1]) - lzE) <= Math.abs(lzE - lz0) * 0.01);
  const steps = []; for (let i = 1; i < fr.length; i++) { const d = Math.log(fr[i][1]) - Math.log(fr[i - 1][1]); if (Math.abs(d) > 1e-6) steps.push(Math.abs(d)); }
  const m = steps.reduce((a, b) => a + b, 0) / (steps.length || 1), sd = Math.sqrt(steps.reduce((a, b) => a + (b - m) ** 2, 0) / (steps.length || 1));
  // 속도가 줄었다가 다시 느는 횟수(재시작 흔적)
  let re = 0; for (let i = 2; i < steps.length; i++) if (steps[i] > steps[i - 1] * 1.3 && steps[i - 1] < steps[i - 2]) re++;
  return { z_start: r1(out.log[0][2] * 100), z_end: r1(zEnd * 100), settle_after_last_input_ms: settle ? r1(settle[0] - lastIn) : null,
    moving_frames: steps.length, step_cv: r1(m ? sd / m : 0), speed_restarts: re };
}

try {
  await page.goto(BASE + "/");
  await page.waitForFunction(() => window.eval("S.L && S.stem && !S.busy"), null, { timeout: 60000 });
  await sleep(800);
  await ev(TOOLS);
  res.photo = await ev("({fruit:S.fruit, stem:S.stem, W:S.W, H:S.H, ids:centers.length})");
  res.stage = await ev("(()=>{const r=stage.getBoundingClientRect();return {w:r.width,h:r.height}})()");
  const W = res.stage.w, H = res.stage.h, cx = W / 2, cy = H / 2;
  const reset = async () => { await ev("stopAnim(); Object.assign(S, fitView()); applyView(); setTool('brush')"); await sleep(150); };

  // ① 끌어서 옮기기 3가지 — 같은 경로(120번 × 4px, 8ms 간격)
  const panRun = async (kind) => {
    await reset();
    if (kind === "hand") await ev("setTool('hand')");
    const st = [];
    if (kind === "space") st.push({ at: 0, fn: `__kev('keydown',' ')` });
    const btn = kind === "middle" ? 1 : 0, buttons = kind === "middle" ? 4 : 1;
    st.push({ at: 5, fn: `__mev('mousedown',${cx},${cy},{button:${btn},buttons:${buttons}})` });
    for (let i = 1; i <= 120; i++) st.push({ at: 5 + i * 8, fn: `__mev('mousemove',${cx}+${i * 4},${cy}+${i * 2},{buttons:${buttons},target:document})` });
    st.push({ at: 5 + 121 * 8, fn: `__mev('mouseup',${cx + 480},${cy + 240},{button:${btn}})` });
    if (kind === "space") st.push({ at: 5 + 122 * 8, fn: `__kev('keyup',' ')` });
    const out = await ev(`__play([${st.map((s) => `{at:${s.at},fn:()=>${s.fn}}`).join(",")}], 300)`);
    const moves = out.log.slice(kind === "space" ? 2 : 1, kind === "space" ? -2 : -1);
    const moved = [r1(out.frames[out.frames.length - 1][2] - out.log[0][3]), r1(out.frames[out.frames.length - 1][3] - out.log[0][4])];
    return { moved_px: moved, expected_px: [480, 240], ...gaps(out.frames), handler_ms: handler(moves), to_frame_ms: toFrame(moves, out.frames),
      ...perFrame(out.frames), drawHud_calls: out.hud, drawHud_ms_total: r1(out.hudMs), applyView_ms_total: r1(out.avMs) };
  };
  res.pan = { hand: await panRun("hand"), space: await panRun("space"), middle: await panRun("middle") };
  console.log("끌기", JSON.stringify(res.pan));
  // ①-2 끌기 한 번의 시간이 어디서 드나: 모양 바꾸기 → 강제 배치 계산(getBoundingClientRect) → 번호 글자 그리기
  await reset();
  res.pan_breakdown = await ev(`(() => {
    const st = document.querySelector('#stage'), n = 60, a = { transform_ms: 0, zpct_ms: 0, forced_layout_ms: 0, hud_clear_ms: 0, hud_numbers_ms: 0 };
    for (let i = 0; i < n; i++) {
      let t = performance.now(); S.ox += 1; world.style.transform = 'translate(' + S.ox + 'px,' + S.oy + 'px) scale(' + S.z + ')'; a.transform_ms += performance.now() - t;
      t = performance.now(); document.querySelector('#zpct').textContent = Math.round(S.z * 100) + '%'; a.zpct_ms += performance.now() - t;
      t = performance.now(); st.getBoundingClientRect(); a.forced_layout_ms += performance.now() - t;
      // applyView 가 매번 하는 «원본 보기» 단추 글자·class 다시 쓰기 → 그 뒤 강제 배치 계산
      const ob = document.querySelector('#orig'); t = performance.now(); ovC.style.opacity = S.alpha; ob.classList.toggle('on', false); ob.setAttribute('aria-pressed', 'false'); ob.textContent = '👁 원본 보기'; a.orig_write_ms = (a.orig_write_ms || 0) + performance.now() - t;
      t = performance.now(); st.getBoundingClientRect(); a.forced_layout_after_orig_ms = (a.forced_layout_after_orig_ms || 0) + performance.now() - t;
      t = performance.now(); hudX.clearRect(0, 0, hud.width, hud.height); a.hud_clear_ms += performance.now() - t;
      t = performance.now(); oHudNums(); a.hud_numbers_ms += performance.now() - t;
    }
    for (const k in a) a[k] = Math.round(a[k] / n * 100) / 100;
    a.numbers = centers.length; a.hud_px = [hud.width, hud.height];
    return a;
    function oHudNums() { hudX.font = 'bold 13px sans-serif'; hudX.textAlign = 'center'; hudX.textBaseline = 'middle'; hudX.lineWidth = 3; hudX.strokeStyle = '#000'; hudX.fillStyle = '#fff';
      for (const [v, cx, cy] of centers) { const x = S.ox + cx * S.z, y = S.oy + cy * S.z; hudX.strokeText(v, x, y); hudX.fillText(v, x, y); } }
  })()`);
  console.log("끌기 쪼개기", JSON.stringify(res.pan_breakdown));

  // ② 확대 단추 한 번 · + 키 한 번 · + 키 누르고 있기(33ms 반복 × 15) · - 키 누르고 있기 · 0(가운데로) · 1(100%)
  const zoomRun = async (steps, settle = 400) => { const out = await ev(`__play([${steps.map((s) => `{at:${s.at},fn:()=>${s.fn}}`).join(",")}], ${settle})`); return { ...zoomAnim(out), ...gaps(out.frames), handler_ms: handler(out.log), ...perFrame(out.frames) }; };
  await reset();
  res.zoom_button_once = await zoomRun([{ at: 0, fn: `(()=>{const t=performance.now();document.querySelector('#zoombar [data-act=zoom-in]').click();return performance.now()-t})()` }]);
  await reset();
  res.plus_key_once = await zoomRun([{ at: 0, fn: `__kev('keydown','+')` }]);
  await reset();
  res.plus_key_held = await zoomRun(Array.from({ length: 15 }, (_, i) => ({ at: i * 33, fn: `__kev('keydown','+')` })));
  await reset();
  res.zoom_button_click5 = await zoomRun(Array.from({ length: 5 }, (_, i) => ({ at: i * 120, fn: `(()=>{const t=performance.now();document.querySelector('#zoombar [data-act=zoom-in]').click();return performance.now()-t})()` })));
  await reset(); await ev("Object.assign(S,{z:S.z*4}); applyView()");
  res.minus_key_held = await zoomRun(Array.from({ length: 15 }, (_, i) => ({ at: i * 33, fn: `__kev('keydown','-')` })));
  await reset(); await ev("S.z*=3; S.ox-=400; applyView()");
  res.fit_key0 = await zoomRun([{ at: 0, fn: `__kev('keydown','0')` }]);
  await reset();
  res.key1_100pct = await zoomRun([{ at: 0, fn: `__kev('keydown','1')` }]);
  // 휠(오늘 고친 것) — 비교용: 휠 한 칸(120) × 10, 50ms 간격
  await reset();
  res.wheel_10notches = await zoomRun(Array.from({ length: 10 }, (_, i) => ({ at: i * 50, fn: `__wev(${cx},${cy},-120)` })));
  console.log("확대", JSON.stringify({ b: res.zoom_button_once, h: res.plus_key_held }));

  // ③ 섞어 쓰기: 확대 애니메이션 중에 끌기 시작 / 휠 굴리기 → 목표를 잃나, 튀나
  await reset();
  {
    const z0 = await ev("S.z");
    const out = await ev(`__play([{at:0,fn:()=>__kev('keydown','+')},{at:40,fn:()=>__mev('mousedown',${cx},${cy},{button:1,buttons:4})},{at:60,fn:()=>__mev('mousemove',${cx + 10},${cy},{buttons:4,target:document})},{at:80,fn:()=>__mev('mouseup',${cx + 10},${cy},{button:1})}],300)`);
    const zE = out.frames[out.frames.length - 1][1];
    res.pan_during_zoom_anim = { zoom_expected_pct: r1(z0 * 1.25 * 100), zoom_got_pct: r1(zE * 100), lost_pct: r1((1 - zE / (z0 * 1.25)) * 100) };
  }
  await reset();
  {
    const out = await ev(`__play([{at:0,fn:()=>__kev('keydown','+')},{at:30,fn:()=>__wev(${cx},${cy},-120)}],300)`);
    const fr = out.frames; let jump = 0;
    for (let i = 1; i < fr.length; i++) jump = Math.max(jump, Math.abs(Math.log(fr[i][1] / fr[i - 1][1])));
    res.wheel_during_zoom_anim = { max_frame_zoom_step_pct: r1((Math.exp(jump) - 1) * 100), note: "휠 한 칸만이면 약 18%" };
  }
  console.log("섞기", JSON.stringify([res.pan_during_zoom_anim, res.wheel_during_zoom_anim]));

  // ④ 더블클릭 맞춤 — 손 도구로 확대·옮긴 뒤 진짜 더블클릭
  await reset(); await ev("S.z*=3; S.ox-=500; S.oy-=200; applyView(); setTool('hand')");
  {
    const before = await ev("({z:S.z,ox:S.ox,oy:S.oy})"), fv = await ev("fitView()");
    const box = await page.locator("#stage").boundingBox();
    await page.mouse.dblclick(box.x + cx, box.y + cy); await sleep(400);
    const after = await ev("({z:S.z,ox:S.ox,oy:S.oy})");
    res.dblclick_hand = { before_z_pct: r1(before.z * 100), after_z_pct: r1(after.z * 100), fit_z_pct: r1(fv.z * 100), fitted: Math.abs(after.z - fv.z) < 1e-3 };
  }

  // ⑤ 붓질 — 맞춤 크기·400% 에서, 붓 10·60 으로 120번 × 3px, 8ms 간격. 손 뗄 때(mouseup) 처리 ms 도
  const brushRun = async (zoomMul, size) => {
    await reset(); await ev(`S.z*=${zoomMul}; S.ox=${cx}-(S.W/2)*S.z; S.oy=${cy}-(S.H/2)*S.z; applyView(); setCur(1); S.size=${size}; setTool('brush')`);
    const st = [{ at: 0, fn: `__mev('mousedown',${cx - 180},${cy},{button:0,buttons:1})` }];
    for (let i = 1; i <= 120; i++) st.push({ at: i * 8, fn: `__mev('mousemove',${cx - 180}+${i * 3},${cy}+${Math.round(Math.sin(i / 8) * 30)},{buttons:1,target:document})` });
    st.push({ at: 121 * 8, fn: `__mev('mouseup',${cx + 180},${cy},{button:0,target:document})` });
    const out = await ev(`__play([${st.map((s) => `{at:${s.at},fn:()=>${s.fn}}`).join(",")}],300)`);
    const r = { mousedown_ms: r1(out.log[0][1]), move_handler_ms: handler(out.log.slice(1, -1)), mouseup_ms: r1(out.log[out.log.length - 1][1]),
      ...gaps(out.frames), drawHud_calls: out.hud, drawHud_ms_total: r1(out.hudMs) };
    await ev("undo()");
    return r;
  };
  res.brush = { fit_s10: await brushRun(1, 10), fit_s60: await brushRun(1, 60), z4_s10: await brushRun(4, 10), z4_s60: await brushRun(4, 60) };
  console.log("붓", JSON.stringify(res.brush));
  // 붓질 없이 마우스만 움직일 때(붓 동그라미 그리기) — 120번
  await reset();
  {
    const st = []; for (let i = 0; i < 120; i++) st.push({ at: i * 8, fn: `__mev('mousemove',${cx - 180}+${i * 3},${cy},{buttons:0,target:document})` });
    const out = await ev(`__play([${st.map((s) => `{at:${s.at},fn:()=>${s.fn}}`).join(",")}],200)`);
    res.hover_move = { handler_ms: handler(out.log), drawHud_calls: out.hud, drawHud_ms_total: r1(out.hudMs), ...gaps(out.frames) };
  }

  // ⑥ 브라우저 기본 동작(진짜 입력): 가운데 버튼 눌렀을 때 기본 동작을 막나 · 단추를 마우스로 누른 뒤 스페이스 끌기가 단추를 또 누르나
  await reset();
  {
    await ev("window.__dp={}; for (const t of ['mousedown','auxclick','mouseup']) window.addEventListener(t,(e)=>{ if(e.button===1) window.__dp[t]=e.defaultPrevented; })");
    const box = await page.locator("#stage").boundingBox();
    await page.mouse.move(box.x + cx, box.y + cy); await page.mouse.down({ button: "middle" }); await page.mouse.move(box.x + cx + 30, box.y + cy); await page.mouse.up({ button: "middle" }); await sleep(100);
    res.middle_default_prevented = await ev("window.__dp");
  }
  await reset();
  {
    await page.click("#zoombar [data-act=zoom-in]"); await sleep(400);
    const z1 = await ev("S.z"), focus = await ev("document.activeElement && (document.activeElement.dataset.act || document.activeElement.id || document.activeElement.tagName)");
    const box = await page.locator("#stage").boundingBox();
    await page.keyboard.down(" "); await page.mouse.move(box.x + 300, box.y + 300); await page.mouse.down(); await page.mouse.move(box.x + 360, box.y + 330, { steps: 5 }); await page.mouse.up(); await page.keyboard.up(" "); await sleep(400);
    const z2 = await ev("S.z");
    res.space_after_button_click = { focused: focus, z_before_pct: r1(z1 * 100), z_after_pct: r1(z2 * 100), button_refired: Math.abs(z2 / z1 - 1) > 0.01 };
  }
  // 창이 초점을 잃는 동안 스페이스를 떼면(알트탭) 끌기 상태가 남나
  await reset();
  {
    await ev("__kev('keydown',' '); window.dispatchEvent(new Event('blur'))");
    res.space_stuck_after_blur = await ev("spaceDown");
    await ev("__kev('keyup',' ')");
  }
  console.log("기본동작", JSON.stringify([res.middle_default_prevented, res.space_after_button_click, res.dblclick_hand, res.space_stuck_after_blur]));
} catch (e) { res.errors.push("script: " + (e.stack || e.message)); console.error(e); }
fs.writeFileSync(path.join(OUT, `${BR}_feel.json`), JSON.stringify(res, null, 1));
await b.close();
console.log(res.errors.length ? "오류 " + res.errors.length : "끝");
