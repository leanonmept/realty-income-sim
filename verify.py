import json, math, sys, os
for _p in ("/workspace/.local/crlibs/usr/lib/x86_64-linux-gnu",
           "/workspace/.libs/root/usr/lib/x86_64-linux-gnu"):
    if os.path.isdir(_p):
        os.environ["LD_LIBRARY_PATH"] = _p + ":" + os.environ.get("LD_LIBRARY_PATH", "")
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8765/"
SHOTS = "/workspace/work/realty-income-sim/_shots"
os.makedirs(SHOTS, exist_ok=True)

TAX = 0.154


def model(shares0, monthly, years, fx, price, div, dg, pg, drip=True):
    mp = (1 + pg / 100) ** (1 / 12) - 1
    md = (1 + dg / 100) ** (1 / 12) - 1
    sh, pr, dps = shares0, price, div
    invested = 0
    months = years * 12
    for m in range(1, months + 1):
        pr *= 1 + mp
        dps *= 1 + md
        if monthly > 0:
            sh += (monthly / fx) / pr
            invested += monthly
        net = sh * dps * (1 - TAX)
        if drip:
            sh += net / pr
    return dict(shares=sh, value_won=sh * pr * fx, invested=invested,
                monthly_net_won=sh * dps * (1 - TAX) * fx,
                monthly_gross_usd=sh * dps)


errors = []
def check(cond, msg):
    if cond:
        print("  PASS", msg)
    else:
        print("  FAIL", msg)
        errors.append(msg)


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True,
                        user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
    page = ctx.new_page()
    console_errors, page_errors, failed = [], [], []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.on("requestfailed", lambda r: failed.append(r.url + " :: " + str(r.failure)))

    print("== load ==")
    resp = page.goto(BASE, wait_until="networkidle")
    check(resp.status == 200, "HTTP 200")
    page.wait_for_timeout(600)

    # ---- structure
    print("== layout / overflow ==")
    dims = page.evaluate("""() => ({
        doc: document.documentElement.scrollWidth,
        body: document.body.scrollWidth,
        vw: window.innerWidth,
        bad: Array.from(document.querySelectorAll('*')).filter(el => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && (r.right > window.innerWidth + 0.6 || r.left < -0.6);
        }).slice(0, 8).map(el => el.tagName + '.' + (el.className||'').toString().slice(0,30) + ' w=' + Math.round(el.getBoundingClientRect().width) + ' r=' + Math.round(el.getBoundingClientRect().right))
    })""")
    print("  dims:", json.dumps(dims, ensure_ascii=False))
    check(dims["doc"] <= 390 and dims["body"] <= 390, "가로 넘침 없음 (scrollWidth 390)")
    check(len(dims["bad"]) == 0, "화면 밖으로 나간 요소 없음")

    # ---- default numbers vs independent model
    print("== default numbers ==")
    st = page.evaluate("() => window.__ri.result.final")
    m = model(0, 500000, 10, 1322, 59.60, 0.2740, 3.0, 2.0)
    print("  page:", {k: round(v, 2) for k, v in st.items() if k in ('shares','valueWon','invested','monthlyNetWon','monthlyGrossUsd')})
    print("  calc:", {k: round(v, 2) for k, v in m.items()})
    check(abs(st["shares"] - m["shares"]) < max(1, m["shares"] * 0.02), "최종 주수 근사 일치")
    check(abs(st["valueWon"] - m["value_won"]) / m["value_won"] < 0.03, "평가금 근사 일치")
    check(abs(st["monthlyNetWon"] - m["monthly_net_won"]) / m["monthly_net_won"] < 0.03, "월 배당(세후) 근사 일치")

    hero = page.inner_text("#heroWon")
    check("원" in hero and len(hero) > 3, "히어로 월 배당 표시: " + hero)
    check(page.inner_text("#taxPill") == "세후", "세후 배지")
    g500 = page.inner_text("#g500")
    check("년" in g500 or "도달" in g500, "목표 50만 도달 시점: " + g500.replace("\n", " "))

    # chart paths
    paths = page.eval_on_selector_all("#chartWrap svg path", "els => els.length")
    check(paths >= 3, "자산 차트 path %d개" % paths)
    page.screenshot(path=SHOTS + "/01-sim-top.png")
    page.evaluate("window.scrollTo(0, 520)")
    page.wait_for_timeout(250)
    page.screenshot(path=SHOTS + "/02-sim-mid.png")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/03-sim-bottom.png")
    page.evaluate("window.scrollTo(0,0)")

    # ---- interactions
    print("== inputs ==")
    before = page.inner_text("#heroWon")
    page.eval_on_selector("#monthlyRange", "el => { el.value = 100; el.dispatchEvent(new Event('input', {bubbles:true})); }")
    page.wait_for_timeout(350)
    after = page.inner_text("#heroWon")
    check(before != after, "월 적립금 100만원 → 월 배당 변화 (%s → %s)" % (before, after))
    check(page.input_value("#monthlyOut") == "100", "숫자 입력칸 100만원 동기화")
    sh100 = page.evaluate("() => window.__ri.state.monthlyWon")
    check(sh100 == 1000000, "state monthlyWon=1000000")

    page.eval_on_selector("#yearsRange", "el => { el.value = 20; el.dispatchEvent(new Event('input', {bubbles:true})); }")
    page.wait_for_timeout(400)
    check("20" in page.inner_text("#heroYears"), "기간 20년 반영")
    page.eval_on_selector("#yearsRange", "el => { el.value = 10; el.dispatchEvent(new Event('input', {bubbles:true})); }")
    page.wait_for_timeout(300)

    drip_on = page.evaluate("() => window.__ri.result.final.shares")
    page.click("#dripSw")
    page.wait_for_timeout(350)
    drip_off = page.evaluate("() => window.__ri.result.final.shares")
    check(drip_off < drip_on, "DRIP OFF → 주수 감소 (%.1f → %.1f)" % (drip_on, drip_off))
    page.click("#dripSw")
    page.wait_for_timeout(300)

    page.click("#taxSw")
    page.wait_for_timeout(300)
    check(page.inner_text("#taxPill") == "세전", "세전 토글 → 배지 세전")
    tax_hero = page.inner_text("#heroWon")
    page.click("#taxSw")
    page.wait_for_timeout(300)
    check(page.inner_text("#heroWon") != tax_hero, "세후로 돌리면 금액 달라짐")

    # type directly into the 만원 box
    page.fill("#monthlyOut", "75")
    page.wait_for_timeout(350)
    check(page.evaluate("() => window.__ri.state.monthlyWon") == 750000, "만원 입력칸 직접 입력 → 75만원")
    check(page.eval_on_selector("#monthlyRange", "el => el.value") == "75", "슬라이더도 75로 동기화")
    # monthly slider back to 50
    page.eval_on_selector("#monthlyRange", "el => { el.value = 50; el.dispatchEvent(new Event('input', {bubbles:true})); }")
    page.wait_for_timeout(300)
    check(page.input_value("#monthlyOut") == "50", "슬라이더 → 입력칸 50 동기화")

    # chart segment switch
    page.click("#chartSeg button[data-chart='div']")
    page.wait_for_timeout(300)
    dp = page.eval_on_selector_all("#chartWrap svg path", "els => els.length")
    check(dp >= 2, "월 배당 차트 렌더 (%d path)" % dp)
    check(page.is_visible("#div-usd-btn"), "달러 보기 토글 표시")
    page.click("#div-usd-btn")
    page.wait_for_timeout(300)
    check("달러" in page.inner_text("#chartLegend"), "달러 차트 전환")
    page.screenshot(path=SHOTS + "/04-sim-chart.png")
    page.click("#chartSeg button[data-chart='assets']")
    page.wait_for_timeout(200)

    # ---- records
    print("== records ==")
    page.click(".tb[data-tab='log']")
    page.wait_for_timeout(300)
    check(page.is_visible("#tab-log"), "기록 탭 열림")
    page.fill("#recShares", "10")
    page.fill("#recPrice", "55.5")
    page.fill("#recFx", "1300")
    page.click("#addRec")
    page.wait_for_timeout(250)
    page.fill("#recShares", "5")
    page.fill("#recPrice", "60")
    page.fill("#recFx", "1350")
    page.click("#addRec")
    page.wait_for_timeout(250)
    check(page.inner_text("#recCount") == "2", "기록 2건")
    recsum = page.inner_text("#recSum")
    check("15주" in recsum.replace(" ", ""), "합계 15주: " + recsum.replace("\n", " | "))
    check("$57.00" in recsum, "평균 매수가 $57.00: " + recsum.replace("\n", " | "))
    page.screenshot(path=SHOTS + "/05-log.png")
    page.click("#applyRec")
    page.wait_for_timeout(400)
    s0 = page.evaluate("() => [window.__ri.state.shares0, window.__ri.state.avgPrice, window.__ri.state.avgFx]")
    print("  applied:", s0)
    check(s0[0] == 15 and abs(s0[1] - 57.0) < 0.01, "기록 반영 (15주 · $57.00)")
    check(page.is_visible("#tab-sim"), "시뮬레이터 탭으로 이동")
    hs = page.evaluate("() => window.__ri.result.final.shares")
    shown = page.inner_text("#heroShares")
    check(abs(float(shown.replace("주", "").replace(",", "")) - hs) < 0.6, "히어로 최종 주수가 계산값과 일치 (%s vs %.1f)" % (shown, hs))

    # delete one record
    page.click(".tb[data-tab='log']")
    page.wait_for_timeout(250)
    page.click(".rec-del")
    page.wait_for_timeout(250)
    check(page.inner_text("#recCount") == "1", "기록 1건 삭제")

    # ---- persistence
    print("== persistence ==")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(500)
    st2 = page.evaluate("() => window.__ri.state")
    check(st2["shares0"] == 15, "reload 후 보유 수량 유지")
    check(len(st2["records"]) == 1, "reload 후 기록 유지")
    check(st2["monthlyWon"] == 500000, "reload 후 적립금 유지")

    # ---- scenario tab
    print("== scenario ==")
    page.click(".tb[data-tab='fx']")
    page.wait_for_timeout(400)
    check(page.is_visible("#tab-fx"), "환율 탭 열림")
    cards = page.eval_on_selector_all(".sc-card", "els => els.length")
    check(cards == 3, "시나리오 카드 3개")
    txt = page.inner_text("#scCards")
    print("  cards:", txt.replace("\n", " | ")[:400])
    ins = page.inner_text("#insightText")
    check(len(ins) > 40, "인사이트 문장: " + ins[:120])
    n_won = page.evaluate("""() => {
        const rs = [window.__ri.state.scStrong, window.__ri.state.scBase, window.__ri.state.scWeak];
        return rs.map(f => { const r = window.__ri.simulate({fxBuy:f, fxValue:f, maxMonths: window.__ri.state.years*12}); return Math.round(r.final.monthlyNetWon); });
    }""")
    print("  월배당(원) by fx:", n_won)
    check(max(n_won) / min(n_won) < 1.15, "원화 배당은 환율에 거의 불변 (%d~%d원)" % (min(n_won), max(n_won)))
    page.screenshot(path=SHOTS + "/06-fx-top.png")
    page.evaluate("window.scrollTo(0, 640)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/07-fx-mid.png")
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/08-fx-bottom.png")
    page.evaluate("window.scrollTo(0,0)")

    # change a scenario rate
    page.fill("#scStrong", "1150")
    page.wait_for_timeout(400)
    n2 = page.evaluate("() => window.__ri.simulate({fxBuy:1150, fxValue:1150, maxMonths:120}).final.monthlyNetWon")
    check(n2 > 0, "원화 강세 1,150원 재계산")
    page.fill("#scStrong", "1200")
    page.wait_for_timeout(300)

    # sens metric
    page.click("#sensSeg button[data-m='usd']")
    page.wait_for_timeout(300)
    check(page.eval_on_selector_all("#sensWrap svg path", "e => e.length") >= 1, "달러 민감도 차트")
    page.click("#sensSeg button[data-m='value']")
    page.wait_for_timeout(300)
    check(page.eval_on_selector_all("#sensWrap svg circle", "e => e.length") >= 3, "평가금 민감도 마커")
    page.click("#sensSeg button[data-m='won']")
    page.wait_for_timeout(200)

    # ---- fx load button (network may fail → fallback)
    page.click(".tb[data-tab='sim']")
    page.wait_for_timeout(300)
    page.click("#fxLoad")
    page.wait_for_timeout(9000)
    status = page.inner_text("#fxStatus")
    print("  fx status:", status)
    check(("실시간" in status) or ("불러오지 못" in status), "환율 불러오기 성공/폴백 동작")

    # ---- pwa
    print("== pwa ==")
    mani = page.evaluate("async () => (await fetch('./manifest.webmanifest')).status")
    check(mani == 200, "manifest 200")
    page.wait_for_timeout(1500)
    swc = page.evaluate("async () => { const r = await navigator.serviceWorker.getRegistration(); return !!r; }")
    check(swc, "서비스워커 등록")

    # ---- reset dialog
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(200)
    page.click("#resetBtn")
    page.wait_for_timeout(300)
    check(page.is_visible("#sheet"), "초기화 확인 시트")
    page.click("#sheetOk")
    page.wait_for_timeout(500)
    check(page.evaluate("() => window.__ri.state.shares0") == 0, "초기화 후 보유 0주")
    check(page.inner_text("#recCount") == "0", "초기화 후 기록 0건")

    # ---- final overflow check on all tabs
    print("== final overflow ==")
    for t in ("sim", "fx", "log"):
        page.click(".tb[data-tab='%s']" % t)
        page.wait_for_timeout(300)
        ov = page.evaluate("() => ({d: document.documentElement.scrollWidth, v: window.innerWidth})")
        check(ov["d"] <= ov["v"], "%s 탭 넘침 없음 (%d/%d)" % (t, ov["d"], ov["v"]))

    check(len(console_errors) == 0, "콘솔 에러 0건: %s" % console_errors[:3])
    check(len(page_errors) == 0, "페이지 에러 0건: %s" % page_errors[:3])
    print("  failed requests:", failed)
    check(len([f for f in failed if 'favicon' not in f and 'er-api' not in f]) == 0, "실패 요청 없음(외부 API 제외)")

    page.click(".tb[data-tab='sim']")
    page.wait_for_timeout(300)
    page.screenshot(path=SHOTS + "/09-sim-final.png")
    b.close()

print("\n==== RESULT:", "ALL PASS" if not errors else "%d FAIL" % len(errors))
for e in errors:
    print(" -", e)
sys.exit(1 if errors else 0)
