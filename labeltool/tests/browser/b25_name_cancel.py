# 옛 툴(/old)에서 이름 창을 취소하면 저장·판정 요청(POST)이 하나도 안 나가는지 진짜 파이어폭스로 본다
# -*- coding: utf-8 -*-
"""b25 — 옛 툴 이름 강제(260929 Codex 지적1 · 코드 C01). 작성: 2026-09-29

이름 칸을 비운 채 ① «저장» 단추 ② Ctrl+S ③ 숫자 1(판정) ④ «맞아요»(확정) 를 누르고 이름 창을
취소한다 → POST 0건 · 붉은 «이름을 적어야 저장됩니다». 대조: 이름을 적으면 저장 POST 가 나간다.
모래상자 포트 5451 고정(w1 레인 규칙).
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import sandbox as L                                      # noqa: E402

SB = os.path.join(L.SB_ROOT, "sb_name")
PORT = 5451
FRUIT = "peach"
HOOK = ("window.__posts = [];"
        "if (!window.__of) { window.__of = window.fetch;"
        " window.fetch = function (u, o) { if (o && String(o.method || '').toUpperCase() === 'POST'"
        " && String(u).indexOf('/api/presence') < 0) window.__posts.push(String(u));"
        " return window.__of.apply(this, arguments); }; }"
        "return 0;")


def posts(b):
    return b.js("return window.__posts.slice()")


def cancel_prompt(b, fire):
    """fire 로 동작을 걸고(겹창이 뜬다) 겹창을 취소한다. 겹창 글을 돌려준다."""
    b.js("setTimeout(function(){ %s }, 0); return 0;" % fire)
    time.sleep(0.8)
    try:
        t = b.alert_text()
        b.alert_cancel()
    except Exception:
        t = None
    time.sleep(0.8)
    return t


def main():
    L.sync(SB)
    L.reset_status(SB)
    p = L.start(port=PORT, sb=SB)
    b = None
    try:
        b = L.browser(w=1366, h=768, base="http://127.0.0.1:%d" % PORT)
        b.js("const s=document.querySelector('#fruit');s.value=arguments[0];"
             "s.dispatchEvent(new Event('change'))", FRUIT)
        b.wait("return document.querySelectorAll('#grid .card').length>0", 60)
        L.close_tour(b)
        b.open_photo(FRUIT)                                      # 목록 첫 사진(정본 제외로 특정 사진이 없을 수 있다)
        L.chk("사진이 열렸다", bool(L.ev(b, "S.stem")), L.ev(b, "S.stem"))
        b.js("document.querySelector('#who').value=''; localStorage.removeItem('who');")
        b.js(HOOK)
        fires = [
            ("① 저장 단추", "document.querySelector('#btn-save').click();"),
            ("② Ctrl+S", "window.dispatchEvent(new KeyboardEvent('keydown',{key:'s',ctrlKey:true,bubbles:true}));"),
            ("③ 숫자 1 판정", "window.dispatchEvent(new KeyboardEvent('keydown',{key:'1',bubbles:true}));"),
            ("④ 맞아요 확정", "document.querySelector('#btn-confirm').click();"),
        ]
        for tag, fire in fires:
            t = cancel_prompt(b, fire)
            L.chk("%s → 이름 창이 떴다" % tag, bool(t) and "이름" in t, t)
            L.chk("%s → 취소하면 POST 0건" % tag, posts(b) == [], posts(b))
        flash = b.js("const e=document.querySelector('#saveflash'); return e ? e.textContent : ''")
        L.chk("취소 뒤 «이름을 적어야 저장됩니다» 안내", "이름을 적어야" in (flash or ""), flash)
        L.chk("이름 칸은 여전히 비어 있다", b.js("return document.querySelector('#who').value") == "")
        # 대조: 이름을 적으면 저장이 나간다
        b.js("document.querySelector('#who').value='b25';")
        b.js("setTimeout(function(){ document.querySelector('#btn-save').click(); }, 0); return 0;")
        for _ in range(20):
            if posts(b):
                break
            time.sleep(0.5)
        L.chk("대조: 이름을 적으면 저장 POST 가 나간다", any("/api/save" in u for u in posts(b)), posts(b))
    finally:
        if b is not None:
            try:
                b.close()
            except Exception:
                pass
        L.stop(p)
    return L.summary("b25_name_cancel")


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
