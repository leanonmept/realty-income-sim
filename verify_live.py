import json, os, sys
for _p in ("/workspace/.local/crlibs/usr/lib/x86_64-linux-gnu",
           "/workspace/.libs/root/usr/lib/x86_64-linux-gnu"):
    if os.path.isdir(_p):
        os.environ["LD_LIBRARY_PATH"] = _p + ":" + os.environ.get("LD_LIBRARY_PATH", "")
from playwright.sync_api import sync_playwright

URL = "https://leanonmept.github.io/realty-income-sim/"
SHOTS = "/workspace/downloads/realty-income-sim"
os.makedirs(SHOTS, exist_ok=True)

TAX = 0.154
def model(monthly, years, fx, price=59.60, div=0.274, dg=3.0, pg=2.0):
    mp = (1 + pg / 100) ** (1 / 12) - 1
    md = (1 + dg / 100) ** (1 / 12) - 1
    sh, pr, dps = 0, price, div
    for _ in range(years * 12):
        pr *= 1 + mp; dps *= 1 + md
        sh += (monthly / fx) / pr
        sh += sh * dps * (1 - TAX) / pr
    return sh, sh * dps * (1 - TAX) * fx

errors = []
def check(cond, msg):
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond: errors.append(msg)

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale="ko-KR",
                        user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
    page = ctx.new_page()
    ces, pes, fails = [], [], []
    page.on("console", lambda m: ces.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: pes.append(str(e)))
    page.on("requestfailed", lambda r: fails.append(r.url + " :: " + str(r.failure)))

    print("== live load ==")
    r = page.goto(URL, wait_until="networkidle", timeout=60000)
    check(r.status == 200, "HTTP %d" % r.status)
    page.wait_for_timeout(1200)
    check("리얼티 인컴" in page.title(), "title: " + page.title())

    dims = page.evaluate("""() => ({doc: document.documentElement.scrollWidth, vw: window.innerWidth,
        bad: Array.from(document.querySelectorAll('*')).filter(el => { const r = el.getBoundingClientRect();
        return r.width > 0 && (r.right > window.innerWidth + 0.6 || r.left < -0.6); }).length})""")
    check(dims["doc"] <= 390 and dims["bad"] == 0, "가로 넘침 없음 (%d/%d, bad=%d)" % (dims["doc"], dims["vw"], dims["bad"]))

    st = page.evaluate("() => window.__ri.result.final")
    ms, mw = model(500000, 10, 1322)
    print("  live:", round(st["shares"], 1), round(st["monthlyNetWon"]), "calc:", round(ms, 1), round(mw))
    check(abs(st["shares"] - ms) < 1, "최종 주수 계산 일치")
    check(abs(st["monthlyNetWon"] - mw) < 100, "월 배당 계산 일치")

    page.screenshot(path=SHOTS + "/01-홈.png")
    page.evaluate("window.scrollTo(0, 620)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/02-적립·기준값.png")
    page.evaluate("window.scrollTo(0, 1180)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/03-목표·차트.png")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/04-요약.png")

    print("== interactions ==")
    page.evaluate("window.scrollTo(0,0)")
    page.fill("#monthlyOut", "100")
    page.wait_for_timeout(400)
    check(page.evaluate("() => window.__ri.state.monthlyWon") == 1000000, "만원 입력 100 반영")
    check(page.eval_on_selector("#monthlyRange", "el => el.value") == "100", "슬라이더 동기화")

    page.click("#dripSw"); page.wait_for_timeout(300)
    check(page.evaluate("() => window.__ri.state.drip") is False, "DRIP OFF")
    page.click("#dripSw"); page.wait_for_timeout(200)

    page.click("#taxSw"); page.wait_for_timeout(250)
    check(page.inner_text("#taxPill") == "세전", "세전 전환")
    page.click("#taxSw"); page.wait_for_timeout(200)

    page.click("#chartSeg button[data-chart='div']"); page.wait_for_timeout(300)
    check(page.eval_on_selector_all("#chartWrap svg path", "e => e.length") >= 2, "월 배당 차트")
    page.screenshot(path=SHOTS + "/05-월배당-차트.png")
    page.click("#chartSeg button[data-chart='assets']"); page.wait_for_timeout(200)

    page.fill("#monthlyOut", "50"); page.wait_for_timeout(300)

    print("== records ==")
    page.click(".tb[data-tab='log']"); page.wait_for_timeout(300)
    page.fill("#recShares", "12"); page.fill("#recPrice", "58.2"); page.fill("#recFx", "1330")
    page.click("#addRec"); page.wait_for_timeout(300)
    page.fill("#recShares", "6"); page.fill("#recPrice", "61.4"); page.fill("#recFx", "1355")
    page.click("#addRec"); page.wait_for_timeout(300)
    check(page.inner_text("#recCount") == "2", "기록 2건")
    page.wait_for_timeout(2900)
    page.screenshot(path=SHOTS + "/06-매수기록.png")
    page.click("#applyRec"); page.wait_for_timeout(400)
    app = page.evaluate("() => [window.__ri.state.shares0, window.__ri.state.avgPrice]")
    check(abs(app[0] - 18) < 0.01 and abs(app[1] - 59.27) < 0.05, "기록 반영 18주 · $59.27 (실제 %s)" % app)

    print("== fx ==")
    page.click(".tb[data-tab='fx']"); page.wait_for_timeout(400)
    check(page.eval_on_selector_all(".sc-card", "e => e.length") == 3, "시나리오 카드 3개")
    check(len(page.inner_text("#insightText")) > 60, "인사이트 문장 생성")
    page.wait_for_timeout(2800)
    page.screenshot(path=SHOTS + "/07-환율-시나리오.png")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/08-환율-민감도.png")
    page.evaluate("window.scrollTo(0,0)")
    page.click("#sensSeg button[data-m='usd']"); page.wait_for_timeout(300)
    check(page.eval_on_selector_all("#sensWrap svg circle", "e => e.length") >= 3, "달러 민감도 마커")
    page.click("#sensSeg button[data-m='won']"); page.wait_for_timeout(200)

    print("== fx api ==")
    page.click(".tb[data-tab='sim']"); page.wait_for_timeout(250)
    page.evaluate("window.scrollTo(0, 900)")
    page.click("#fxLoad"); page.wait_for_timeout(7000)
    fs = page.inner_text("#fxStatus")
    check("실시간" in fs or "불러오지 못" in fs, "환율 API: " + fs)

    print("== pwa ==")
    page.wait_for_timeout(1200)
    check(page.evaluate("async () => !!(await navigator.serviceWorker.getRegistration())"), "서비스워커 등록")
    m = page.evaluate("async () => { const r = await fetch('./manifest.webmanifest'); const j = await r.json(); return [r.status, j.short_name, j.icons.length]; }")
    check(m[0] == 200 and m[2] == 3, "manifest %s · %s · 아이콘 %d" % (m[0], m[1], m[2]))
    ctrl = page.evaluate("() => !!navigator.serviceWorker.controller")
    print("  sw controller:", ctrl)

    print("== reload persistence ==")
    page.reload(wait_until="networkidle"); page.wait_for_timeout(900)
    s2 = page.evaluate("() => window.__ri.state")
    check(abs(s2["shares0"] - 18) < 0.01 and len(s2["records"]) == 2, "reload 후 기록·보유 유지")

    print("== reset ==")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(200)
    page.click("#resetBtn"); page.wait_for_timeout(300)
    page.click("#sheetOk"); page.wait_for_timeout(500)
    check(page.evaluate("() => window.__ri.state.shares0") == 0, "초기화 완료")

    print("== final ==")
    for t in ("sim", "fx", "log"):
        page.click(".tb[data-tab='%s']" % t); page.wait_for_timeout(250)
        d = page.evaluate("() => document.documentElement.scrollWidth")
        check(d <= 390, "%s 탭 넘침 없음 (%d)" % (t, d))
    check(len(ces) == 0, "콘솔 에러 0건 %s" % ces[:2])
    check(len(pes) == 0, "페이지 에러 0건 %s" % pes[:2])
    check(len([f for f in fails if "er-api" not in f]) == 0, "실패 요청 %s" % fails)
    page.click(".tb[data-tab='sim']"); page.wait_for_timeout(300)
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=SHOTS + "/00-대표.png")
    b.close()

print("\n==== LIVE RESULT:", "ALL PASS" if not errors else "%d FAIL" % len(errors))
for e in errors: print(" -", e)
sys.exit(1 if errors else 0)
