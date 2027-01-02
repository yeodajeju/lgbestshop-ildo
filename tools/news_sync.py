#!/usr/bin/env python3
"""구글 시트의 행사(Sheet1)·소식 탭을 읽어, AI 검색 봇과 검색엔진이 읽을 수 있는 글자 페이지(news.html)를 만들고
홈페이지(index.html) 머리말의 행사 구조화 데이터(EVENTS-LD)를 갱신합니다.
홈페이지 화면의 달력·소식 창은 방문자 브라우저에서 시트를 불러오기 때문에 봇에게는 보이지 않습니다. 이 파일이 그 빈자리를 채웁니다.
시트를 못 읽거나 내용이 비정상이면 기존 파일을 그대로 둡니다."""
import csv, datetime, html, io, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SID = "1J5hu3hDcTIz06vqbekt9tCxIqdXugyODjTWuDaTDxvo"
BASE = "https://docs.google.com/spreadsheets/d/%s/gviz/tq?tqx=out:csv&sheet=%s"
SITE = "https://lgbestshop-ildo.kr"
KST = datetime.timezone(datetime.timedelta(hours=9))
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
START, END = "<!-- EVENTS-LD:START", "<!-- EVENTS-LD:END -->"
NOTICE = "행사제품 및 혜택은 모델, 기간, 수량에 따라 상이할 수 있으며 LG전자 공식 행사 기준입니다."
MAX_NEWS, PAST_DAYS = 20, 60

def rows_of(text):
    return [[(c or "").strip() for c in r] for r in csv.reader(io.StringIO(text.lstrip("\ufeff")))][1:]

def parse_events(text):
    out = []
    for c in rows_of(text):
        c += [""] * 8
        if DATE.match(c[0]) and DATE.match(c[1]):
            out.append({"start": c[0], "end": c[1], "title": c[2], "desc": c[3]})
        elif DATE.match(c[0]) and c[1]:
            out.append({"start": c[0], "end": c[0], "title": c[1], "desc": c[2]})
    return [e for e in out if e["title"]]

def parse_news(text):
    out = []
    for c in rows_of(text):
        c += [""] * 7
        if not c[0]:
            continue
        link = c[4] if c[4].startswith("https://") else ""
        out.append({"title": c[0], "start": c[1], "end": c[2], "tag": c[3] or "소식", "url": link, "desc": c[6]})
    out.reverse()  # 시트는 아래로 갈수록 최신
    return out[:MAX_NEWS]

def body(text):
    """시트 글을 문단으로. ※ 고지 문구는 페이지 맨 아래에 한 번만 넣으므로 본문에서는 뺀다."""
    lines = [l.strip() for l in (text or "").replace("\r", "").split("\n")]
    lines = [l for l in lines if l and not l.lstrip("※ ").startswith("행사제품 및 혜택은")]
    return "".join("<p>%s</p>" % html.escape(l) for l in lines)

def plain(text, n=300):
    t = re.sub(r"\s+", " ", (text or "").replace("※", " ")).strip()
    return t[:n]

def period(a, b):
    f = lambda d: "%d.%d.%d" % tuple(int(x) for x in d.split("-")) if DATE.match(d or "") else (d or "")
    return f(a) if (not b or a == b) else "%s ~ %s" % (f(a), f(b))

def event_ld(events):
    items = [{
        "@context": "https://schema.org", "@type": "SaleEvent", "name": e["title"],
        "startDate": e["start"], "endDate": e["end"], "description": plain(e["desc"]),
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "eventStatus": "https://schema.org/EventScheduled",
        "url": SITE + "/news",
        "location": {"@type": "Place", "name": "LG전자 베스트샵 일도점",
                     "address": {"@type": "PostalAddress", "streetAddress": "동광로 157", "addressLocality": "제주시",
                                 "addressRegion": "제주특별자치도", "addressCountry": "KR"}},
        "organizer": {"@id": SITE + "/#store"},
    } for e in events]
    if not items:
        return ""
    return '<script type="application/ld+json">\n%s\n</script>\n' % json.dumps(items, ensure_ascii=False, indent=1).replace("</", "<\\/")

def page(now_ev, past_ev, news, today):
    e = html.escape
    def ev_block(x):
        return '<article class="it"><div class="meta">%s</div><h3>%s</h3>%s</article>' % (e(period(x["start"], x["end"])), e(x["title"]), body(x["desc"]))
    def news_block(x):
        more = '<p><a class="more" href="%s" target="_blank" rel="noopener">자세히 보기 →</a></p>' % e(x["url"]) if x["url"] else ""
        return '<article class="it"><div class="meta">%s · %s</div><h3>%s</h3>%s%s</article>' % (e(x["tag"]), e(period(x["start"], x["end"])), e(x["title"]), body(x["desc"]), more)
    now_html = "".join(ev_block(x) for x in now_ev) or '<p class="none">지금은 등록된 행사가 없습니다. 매장으로 문의해 주세요.</p>'
    past_html = ('<h2>지난 행사</h2>' + "".join(ev_block(x) for x in past_ev)) if past_ev else ""
    news_html = ('<h2>일도점 소식</h2>' + "".join(news_block(x) for x in news)) if news else ""
    names = ", ".join(x["title"] for x in now_ev[:3])
    desc = "LG전자 베스트샵 일도점(제주시 동광로 157)에서 지금 진행 중인 행사와 매장 소식입니다." + (" 진행 중: %s." % names if names else "")
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "@id": SITE + "/news#news", "url": SITE + "/news",
          "name": "LG전자 베스트샵 일도점 소식·행사", "inLanguage": "ko", "dateModified": today,
          "about": {"@id": SITE + "/#store"}}
    return TEMPLATE.format(desc=e(desc), ld=json.dumps(ld, ensure_ascii=False, indent=1), today=e(period(today, "")),
                           now=now_html, past=past_html, news=news_html, notice=e(NOTICE), events_ld=event_ld(now_ev))

TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>지금 진행 중인 행사·소식 | LG전자 베스트샵 일도점 (제주)</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="https://lgbestshop-ildo.kr/news">
<meta property="og:type" content="website">
<meta property="og:title" content="지금 진행 중인 행사·소식 | LG전자 베스트샵 일도점">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="https://lgbestshop-ildo.kr/news">
<meta property="og:image" content="https://lgbestshop-ildo.kr/images/store/front.jpg">
<script type="application/ld+json">
{ld}
</script>
{events_ld}<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>
:root{{--red:#C8102E;--red-dark:#9e0c23;--ink:#111;--line:#DCDCDC;--soft:#F7F7F5;--mut:#6B6B6B;--sans:'Pretendard Variable',Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Noto Sans KR',sans-serif}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:var(--sans);color:var(--ink);background:#fff;word-break:keep-all;letter-spacing:-.01em;line-height:1.7}}
a{{color:inherit}}
nav{{position:sticky;top:0;z-index:10;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 6%;height:60px;background:#fff;border-bottom:1px solid #E6E6E6}}
.logo{{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:700;font-size:16px}}
.logo-mark{{width:36px;height:36px;background:var(--red);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px;border-radius:6px;flex:none}}
.nav-r{{display:flex;gap:6px}}
.btn{{display:inline-block;padding:10px 16px;font-size:15px;font-weight:700;text-decoration:none;border:1px solid var(--ink);line-height:1.2;white-space:nowrap}}
.btn-p{{background:var(--red);border-color:var(--red);color:#fff}}
.btn-p:hover{{background:var(--red-dark)}}
.btn-o{{background:#fff;color:var(--ink)}}
.btn-o:hover{{background:var(--ink);color:#fff}}
.btn:focus-visible,a:focus-visible{{outline:2px solid var(--ink);outline-offset:3px}}
main{{max-width:860px;margin:0 auto;padding:56px 6% 72px}}
.badge{{font-size:14px;font-weight:700;letter-spacing:.12em;color:var(--red)}}
h1{{font-size:clamp(30px,4.2vw,48px);font-weight:800;line-height:1.25;letter-spacing:-.04em;margin:10px 0 20px}}
.lead{{font-size:19px;font-weight:500;color:#333}}
h2{{font-size:26px;font-weight:800;letter-spacing:-.03em;margin:56px 0 0;padding-bottom:14px;border-bottom:1px solid var(--ink)}}
.it{{padding:24px 0;border-bottom:1px solid var(--line)}}
.it .meta{{font-size:15px;font-weight:700;color:var(--red)}}
.it h3{{font-size:22px;font-weight:700;line-height:1.4;letter-spacing:-.02em;margin:4px 0 8px}}
.it p{{font-size:18px;color:#333}}
.it p+p{{margin-top:6px}}
.more{{font-weight:700;text-decoration:none;border-bottom:2px solid var(--ink)}}
.none{{padding:24px 0;font-size:18px;color:#444}}
.notice{{margin-top:28px;font-size:15px;color:var(--mut)}}
.cta{{margin-top:48px;padding:32px 28px;background:var(--soft);border:1px solid var(--line)}}
.cta h2{{font-size:24px;margin:0 0 6px;padding:0;border:0}}
.cta p{{font-size:17px;color:#444;margin-bottom:20px}}
.cta-b{{display:flex;gap:10px;flex-wrap:wrap}}
.cta .btn{{padding:16px 24px;font-size:17px}}
.back{{display:inline-block;margin-top:36px;font-size:16px;font-weight:700;text-decoration:none;border-bottom:2px solid var(--ink);padding-bottom:3px}}
footer{{background:#111;padding:40px 6%;color:rgba(255,255,255,.6);font-size:14px;line-height:1.8}}
footer .fn{{font-size:17px;font-weight:700;color:#fff;margin-bottom:4px}}
footer a{{color:rgba(255,255,255,.75);text-decoration:none;margin-right:14px}}
footer .fl{{margin-top:12px}}
@media(max-width:640px){{nav{{padding:0 5%}}.logo span.t{{display:none}}.btn{{padding:12px 12px;font-size:15px}}main{{padding:40px 6% 56px}}.it p,.lead{{font-size:17px}}.cta .btn{{flex:1;text-align:center}}}}
</style>
<script async src="https://www.googletagmanager.com/gtag/js?id=G-K97HQJ0YLG"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', 'G-K97HQJ0YLG');
  gtag('config', 'AW-11474446669');
</script>
</head>
<body>
<nav>
  <a class="logo" href="/"><span class="logo-mark">LG</span><span class="t">베스트샵 일도점</span></a>
  <div class="nav-r">
    <a class="btn btn-o" href="tel:0647587722" onclick="gtag('event','phone_click',{{event_category:'conversion',event_label:'news_nav'}});">전화상담</a>
    <a class="btn btn-p" href="/#reservation" onclick="gtag('event','reservation_form_click',{{event_category:'conversion',event_label:'news_nav'}});">상담 예약</a>
  </div>
</nav>
<main>
  <div class="badge">NEWS · {today} 기준</div>
  <h1>지금 진행 중인 행사·소식</h1>
  <p class="lead">LG전자 베스트샵 일도점은 1994년에 문을 연, 제주도내에서 가장 오래된 LG가전 전문 매장입니다. 제주시 동광로 157 매장에서 지금 진행 중인 행사와 최근 소식을 모았습니다.</p>
  <h2>지금 진행 중인 행사</h2>
  {now}
  {news}
  {past}
  <p class="notice">※ {notice}</p>
  <div class="cta">
    <h2>행사 내용이 궁금하신가요?</h2>
    <p>전화 주시거나 상담을 예약해 주세요. 예약 없이 방문하셔도 됩니다.</p>
    <div class="cta-b">
      <a class="btn btn-p" href="/#reservation" onclick="gtag('event','reservation_form_click',{{event_category:'conversion',event_label:'news_cta'}});">상담 예약하기</a>
      <a class="btn btn-o" href="tel:0647587722" onclick="gtag('event','phone_click',{{event_category:'conversion',event_label:'news_cta'}});">전화상담 064-758-7722</a>
    </div>
  </div>
  <a class="back" href="/">일도점 홈페이지로 →</a>
</main>
<footer>
  <div class="fn">LG전자 베스트샵 일도점</div>
  <div>제주시 동광로 157<br>064-758-7722<br>월~금 10:30 – 20:30 / 토 10:30 – 20:00 / 일 11:00 – 20:00<br>명절 전날·당일 휴무</div>
  <div class="fl">
    <a href="/faq">자주 묻는 질문</a>
    <a href="https://www.instagram.com/lgbestshop_ildo/" target="_blank" rel="noopener">인스타그램</a>
    <a href="https://blog.naver.com/lg_bestshop_ildo" target="_blank" rel="noopener">네이버블로그</a>
    <a href="https://m.place.naver.com/place/1607379211/home" target="_blank" rel="noopener">네이버플레이스</a>
  </div>
</footer>
</body>
</html>
"""

def build(ev_csv, news_csv, today):
    events, news = parse_events(ev_csv), parse_news(news_csv)
    cutoff = (datetime.date.fromisoformat(today) - datetime.timedelta(days=PAST_DAYS)).isoformat()
    now_ev = sorted([e for e in events if e["end"] >= today], key=lambda e: e["start"])
    past_ev = sorted([e for e in events if cutoff <= e["end"] < today], key=lambda e: e["end"], reverse=True)
    seen, dedup = set(), []
    for e in past_ev:  # 같은 행사가 기간을 나눠 여러 줄이면 한 번만
        if e["title"] not in seen and e["title"] not in {x["title"] for x in now_ev}:
            seen.add(e["title"]); dedup.append(e)
    return events, now_ev, page(now_ev, dedup, news, today), event_ld(now_ev)

def main():
    import requests
    from urllib.parse import quote
    today = datetime.datetime.now(KST).date().isoformat()
    try:
        ev = requests.get(BASE % (SID, "Sheet1"), timeout=30); ev.raise_for_status()
        nw = requests.get(BASE % (SID, quote("소식")), timeout=30); nw.raise_for_status()
        ev.encoding = nw.encoding = "utf-8"
    except Exception as e:
        print("시트를 읽지 못해 그대로 둡니다:", type(e).__name__); return 0
    events, now_ev, page_html, ld = build(ev.text, nw.text, today)
    if len(events) < 3:
        print("행사 %d건만 읽혀서 바꾸지 않습니다." % len(events)); return 0
    changed = False
    p = ROOT / "news.html"
    old = p.read_text(encoding="utf-8") if p.exists() else ""
    strip = lambda t: re.sub(r"NEWS · [^<]*기준|\"dateModified\": \"[^\"]*\"", "", t)
    if strip(old) != strip(page_html):
        p.write_text(page_html, encoding="utf-8"); changed = True
    idx = ROOT / "index.html"; t = idx.read_text(encoding="utf-8")
    if START in t and END in t:
        a = t.index("\n", t.index(START)) + 1; b = t.index(END)
        new = t[:a] + ld + t[b:]
        if new != t:
            idx.write_text(new, encoding="utf-8"); changed = True
    if changed:
        sm = ROOT / "sitemap.xml"
        sm.write_text(re.sub(r"<lastmod>[^<]*</lastmod>", "<lastmod>%s</lastmod>" % today, sm.read_text(encoding="utf-8")), encoding="utf-8")
    print("진행 중 행사 %d건 반영" % len(now_ev) if changed else "변경 없음")
    return 0

if __name__ == "__main__":
    sys.exit(main())
