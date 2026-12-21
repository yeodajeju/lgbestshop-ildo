#!/usr/bin/env python3
"""구글 시트의 '소식'·'이벤트' 탭을 읽어 news.html(소식·행사 페이지)을 글자로 만들어 둡니다.

홈페이지의 소식 창과 행사 달력은 방문자가 열었을 때 시트에서 불러오는 방식이라,
검색엔진이나 AI가 페이지를 읽으면 빈칸으로 보입니다. 이 스크립트가 같은 내용을
미리 글자로 적어 둔 페이지를 만들어 그 빈칸을 메웁니다. 시트 내용은 바꾸지 않습니다.
"""
import csv, datetime, html, io, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEET_ID = "1J5hu3hDcTIz06vqbekt9tCxIqdXugyODjTWuDaTDxvo"
KST = datetime.timezone(datetime.timedelta(hours=9))
SITE = "https://lgbestshop-ildo.kr"
PAST_LIMIT = 15
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NOTICE = "행사제품 및 혜택은 모델, 기간, 수량에 따라 상이할 수 있으며 LG전자 공식 행사 기준입니다."


def fetch_rows(tab):
    """시트 탭 하나를 표(행 목록)로 읽습니다. 첫 줄(머리글)은 뺍니다."""
    import requests
    from urllib.parse import quote
    url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet={quote(tab)}"
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; ildo-news-sync)"})
    r.raise_for_status()
    text = r.content.decode("utf-8-sig")
    if text.lstrip().startswith("<"):
        raise RuntimeError(f"'{tab}' 탭이 표가 아닌 화면으로 내려왔습니다 (시트 공개 설정 확인 필요)")
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))][1:]


def load():
    fx = os.environ.get("ILDO_FIXTURE")
    if fx:
        d = json.loads(Path(fx).read_text(encoding="utf-8"))
        return d["news"], d["events"]
    return fetch_rows("소식"), fetch_rows("이벤트")


def day(s):
    return datetime.date.fromisoformat(s) if DATE_RE.match(s or "") else None


def col(row, i):
    return row[i] if len(row) > i else ""


def parse_news(rows):
    out = []
    for r in rows:
        title = col(r, 0)
        if not title:
            continue
        start, end = day(col(r, 1)), day(col(r, 2))
        photos = [p.strip() for p in re.split(r"[,|]", col(r, 5)) if p.strip()]
        local = next((p for p in photos if p.startswith("images/") and (ROOT / p).is_file()), "")
        out.append({"title": title, "start": start, "end": end or start, "tag": col(r, 3) or "소식",
                    "body": col(r, 6), "img": local})
    return out


def parse_events(rows):
    out = []
    for r in rows:
        a, b = day(col(r, 0)), day(col(r, 1))
        if a and b:
            title, desc = col(r, 2), col(r, 3)
        elif a and col(r, 1):  # 하루짜리: 날짜, 제목, 내용
            b, title, desc = a, col(r, 1), col(r, 2)
        else:
            continue
        if title:
            out.append({"title": title, "start": a, "end": b, "body": desc})
    return out


def status(item, today):
    if item["start"] is None:
        return "now"
    if item["end"] < today:
        return "past"
    return "soon" if item["start"] > today else "now"


def period(item):
    a, b = item["start"], item["end"]
    if a is None:
        return ""
    f = lambda d: f"{d.year}. {d.month}. {d.day}."
    return f(a) if a == b else f"{f(a)} ~ {f(b)}"


def body_html(text):
    return html.escape(text.strip()).replace("\n", "<br>\n")


def slug(i):
    return f"news-{i + 1}"


def render(news, events, today):
    e = html.escape
    cur_news = [n for n in news if status(n, today) in ("now", "soon")]
    cur_news.sort(key=lambda n: (n["start"] or today), reverse=True)
    cur_events = sorted([x for x in events if status(x, today) in ("now", "soon")], key=lambda x: (x["start"], x["end"]))
    past = [("소식", n) for n in news if status(n, today) == "past"] + [("행사", x) for x in events if status(x, today) == "past"]
    past.sort(key=lambda t: t[1]["end"], reverse=True)
    past = past[:PAST_LIMIT]

    parts = []
    if cur_news:
        parts.append('<section class="blk"><h2>지금 진행 중인 소식</h2>')
        for i, n in enumerate(cur_news):
            label = "예정" if status(n, today) == "soon" else "진행 중"
            img = f'<img class="thumb" src="/{e(n["img"])}" alt="{e(n["title"])}" loading="lazy" width="320">' if n["img"] else ""
            parts.append(f'''<article class="post" id="{slug(i)}">
  <div class="meta"><span class="st">{label}</span><span class="tag">{e(n["tag"])}</span><time>{e(period(n))}</time></div>
  <h3>{e(n["title"])}</h3>
  {img}
  <div class="body">{body_html(n["body"])}</div>
</article>''')
        parts.append("</section>")
    else:
        parts.append('<section class="blk"><h2>지금 진행 중인 소식</h2><p class="empty">지금은 등록된 소식이 없습니다. 진행 중인 혜택은 매장으로 문의해 주세요.</p></section>')

    if cur_events:
        parts.append('<section class="blk"><h2>행사 일정</h2><ul class="cal">')
        for x in cur_events:
            label = "예정" if status(x, today) == "soon" else "진행 중"
            desc = f'<div class="d">{body_html(x["body"])}</div>' if x["body"] else ""
            parts.append(f'<li><div class="meta"><span class="st">{label}</span><time>{e(period(x))}</time></div><strong>{e(x["title"])}</strong>{desc}</li>')
        parts.append("</ul></section>")

    if past:
        parts.append('<section class="blk"><h2>지난 소식·행사</h2><p class="note">아래는 이미 끝난 행사입니다. 일도점이 그동안 진행해 온 내용을 참고용으로 남겨 둡니다.</p><ul class="past">')
        for kind, x in past:
            parts.append(f'<li><span class="st end">종료</span><time>{e(period(x))}</time> <span>{e(x["title"])}</span></li>')
        parts.append("</ul></section>")

    stamp = f"{today.year}년 {today.month}월 {today.day}일"
    names = ", ".join(n["title"] for n in cur_news[:3])
    desc = f"LG전자 베스트샵 일도점(제주시 동광로 157)의 진행 중인 소식과 행사 일정. {stamp} 기준" + (f": {names}" if names else "")
    ld = {
        "@context": "https://schema.org", "@type": "CollectionPage", "@id": f"{SITE}/news#page",
        "url": f"{SITE}/news", "name": "LG전자 베스트샵 일도점 소식·행사", "inLanguage": "ko",
        "dateModified": today.isoformat(), "about": {"@id": f"{SITE}/#store"},
        "hasPart": [{"@type": "Article", "headline": n["title"], "url": f"{SITE}/news#{slug(i)}",
                     **({"datePublished": n["start"].isoformat()} if n["start"] else {})} for i, n in enumerate(cur_news)],
    }
    return TEMPLATE.replace("{{DESC}}", e(desc[:300])).replace("{{LD}}", json.dumps(ld, ensure_ascii=False, indent=2)) \
        .replace("{{STAMP}}", stamp).replace("{{CONTENT}}", "\n".join(parts)).replace("{{NOTICE}}", NOTICE)


TEMPLATE = '''<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0"/>
<title>일도점 소식·행사 | LG전자 베스트샵 일도점 (제주)</title>
<meta name="description" content="{{DESC}}">
<link rel="canonical" href="https://lgbestshop-ildo.kr/news">
<meta property="og:type" content="website">
<meta property="og:title" content="일도점 소식·행사 | LG전자 베스트샵 일도점 (제주)">
<meta property="og:url" content="https://lgbestshop-ildo.kr/news">
<script type="application/ld+json">
{{LD}}
</script>
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>
:root{--red:#C8102E;--red-dark:#9e0c23;--ink:#111;--line:#DCDCDC;--soft:#F7F7F5;--mut:#6B6B6B;--sans:'Pretendard Variable',Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Noto Sans KR',sans-serif}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:var(--sans);color:var(--ink);background:#fff;word-break:keep-all;letter-spacing:-.01em;line-height:1.7}
a{color:inherit}
nav{position:sticky;top:0;z-index:10;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 6%;height:60px;background:#fff;border-bottom:1px solid #E6E6E6}
.logo{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:700;font-size:16px}
.logo-mark{width:36px;height:36px;background:var(--red);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px;border-radius:6px;flex:none}
.nav-r{display:flex;gap:6px}
.btn{display:inline-block;padding:10px 16px;font-size:15px;font-weight:700;text-decoration:none;border:1px solid var(--ink);line-height:1.2;white-space:nowrap}
.btn-p{background:var(--red);border-color:var(--red);color:#fff}
.btn-p:hover{background:var(--red-dark)}
.btn-o{background:#fff;color:var(--ink)}
.btn-o:hover{background:var(--ink);color:#fff}
main{max-width:860px;margin:0 auto;padding:56px 6% 72px}
.badge{font-size:14px;font-weight:700;letter-spacing:.12em;color:var(--red)}
h1{font-size:clamp(30px,4.2vw,48px);font-weight:800;line-height:1.25;letter-spacing:-.04em;margin:10px 0 20px}
.lead{font-size:18px;color:#333}
.asof{margin-top:10px;font-size:15px;color:var(--mut)}
.blk{margin-top:52px;border-top:1px solid var(--ink);padding-top:26px}
.blk>h2{font-size:26px;font-weight:800;letter-spacing:-.03em;margin-bottom:8px}
.post{padding:26px 0;border-bottom:1px solid var(--line)}
.post:last-child{border-bottom:0}
.meta{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:14px;color:var(--mut);margin-bottom:8px}
.st{font-size:13px;font-weight:700;color:#fff;background:var(--red);padding:2px 8px}
.st.end{background:#fff;color:var(--mut);border:1px solid var(--line);margin-right:8px}
.tag{font-weight:700;color:var(--ink)}
.post h3{font-size:21px;font-weight:700;line-height:1.4;letter-spacing:-.02em;margin-bottom:12px}
.thumb{display:block;width:100%;max-width:320px;height:auto;margin:0 0 14px;border:1px solid var(--line)}
.body{font-size:17px;color:#333}
.cal,.past{list-style:none}
.cal li{padding:18px 0;border-bottom:1px solid var(--line)}
.cal li:last-child{border-bottom:0}
.cal strong{font-size:18px;font-weight:700}
.cal .d{font-size:16px;color:#444;margin-top:4px}
.note,.empty{font-size:15px;color:var(--mut);margin-bottom:10px}
.past li{padding:9px 0;border-bottom:1px solid #EEE;font-size:16px;color:#444}
.past time{color:var(--mut);font-size:14px;margin-right:6px}
.cta{margin-top:52px;padding:32px 28px;background:var(--soft);border:1px solid var(--line)}
.cta h2{font-size:24px;font-weight:800;letter-spacing:-.03em;margin-bottom:6px}
.cta p{font-size:17px;color:#444;margin-bottom:20px}
.cta-b{display:flex;gap:10px;flex-wrap:wrap}
.cta .btn{padding:16px 24px;font-size:17px}
.legal{margin-top:28px;font-size:14px;color:var(--mut)}
.links{margin-top:28px;display:flex;gap:22px;flex-wrap:wrap}
.links a{font-size:16px;font-weight:700;text-decoration:none;border-bottom:2px solid var(--ink);padding-bottom:3px}
footer{background:#111;border-top:1px solid #333;padding:40px 6%;color:rgba(255,255,255,.55);font-size:14px;line-height:1.8}
footer .fn{font-size:17px;font-weight:700;color:#fff;margin-bottom:4px}
footer a{color:rgba(255,255,255,.7);text-decoration:none;margin-right:14px}
footer .fl{margin-top:12px}
@media(max-width:640px){
  nav{padding:0 5%}
  .logo span.t{display:none}
  .btn{padding:9px 12px;font-size:14px}
  main{padding:40px 5% 56px}
  .lead{font-size:17px}
  .blk>h2{font-size:23px}
  .post h3{font-size:19px}
  .cta{padding:26px 20px}
  .cta .btn{flex:1;text-align:center;padding:16px 12px}
}
</style>
<!-- Meta Pixel Code -->
<script>
!function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?
n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;
n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;
t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}
(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');
fbq('init', '1281019244163400');
fbq('track', 'PageView');
</script>
<noscript><img height="1" width="1" style="display:none"
src="https://www.facebook.com/tr?id=1281019244163400&ev=PageView&noscript=1"/></noscript>
<!-- End Meta Pixel Code -->

<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-K97HQJ0YLG"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){dataLayer.push(arguments);}
  gtag('js', new Date());
  gtag('config', 'G-K97HQJ0YLG');
  gtag('config', 'AW-11474446669');
</script>
</head>
<body>

<nav>
  <a class="logo" href="/"><span class="logo-mark">LG</span><span class="t">베스트샵 일도점</span></a>
  <div class="nav-r">
    <a class="btn btn-o" href="tel:0647587722" onclick="gtag('event','phone_click',{event_category:'conversion',event_label:'news_nav'}); fbq('track','Contact');">전화상담</a>
    <a class="btn btn-p" href="/#reservation" onclick="gtag('event','reservation_form_click',{event_category:'conversion',event_label:'news_nav'}); fbq('track','Lead');">상담 예약</a>
  </div>
</nav>

<main>
  <div class="badge">SINCE 1994</div>
  <h1>일도점 소식·행사</h1>
  <p class="lead">제주도내에서 가장 오래된 LG가전 전문 매장, LG전자 베스트샵 일도점(제주시 동광로 157)에서 지금 진행 중인 소식과 행사 일정입니다.</p>
  <p class="asof">{{STAMP}} 기준</p>

{{CONTENT}}

  <div class="cta">
    <h2>자세한 내용은 매장에서 확인하세요</h2>
    <p>우리 집에 어떤 행사가 맞는지는 매니저가 함께 확인해 드립니다. 예약 없이 방문하셔도 됩니다.</p>
    <div class="cta-b">
      <a class="btn btn-p" href="tel:0647587722" onclick="gtag('event','phone_click',{event_category:'conversion',event_label:'news_cta'}); fbq('track','Contact');">전화상담 064-758-7722</a>
      <a class="btn btn-o" href="/#reservation" onclick="gtag('event','reservation_form_click',{event_category:'conversion',event_label:'news_cta'}); fbq('track','Lead');">상담 예약하기</a>
    </div>
  </div>

  <p class="legal">※ {{NOTICE}}</p>

  <div class="links">
    <a href="/">일도점 홈페이지로 →</a>
    <a href="/faq">자주 묻는 질문 →</a>
  </div>
</main>

<footer>
  <div class="fn">LG전자 베스트샵 일도점</div>
  <div>제주시 동광로 157<br>064-758-7722<br>월~금 10:30 – 20:30 / 토 10:30 – 20:00 / 일 11:00 – 20:00<br>명절 전날·당일 휴무</div>
  <div class="fl">
    <a href="https://www.instagram.com/lgbestshop_ildo/" target="_blank" rel="noopener">인스타그램</a>
    <a href="https://blog.naver.com/lg_bestshop_ildo" target="_blank" rel="noopener">네이버블로그</a>
    <a href="https://m.place.naver.com/place/1607379211/home" target="_blank" rel="noopener">네이버플레이스</a>
  </div>
</footer>

</body>
</html>
'''


def update_sitemap(today):
    sm = ROOT / "sitemap.xml"
    text = sm.read_text(encoding="utf-8")
    loc = f"<loc>{SITE}/news</loc>"
    entry = f"  <url>\n    {loc}\n    <lastmod>{today.isoformat()}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>0.8</priority>\n  </url>\n"
    if loc in text:
        text = re.sub(r"(<loc>" + re.escape(f"{SITE}/news") + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)", rf"\g<1>{today.isoformat()}\g<2>", text)
    else:
        text = text.replace("</urlset>", entry + "</urlset>")
    sm.write_text(text, encoding="utf-8")


def main():
    today = datetime.datetime.now(KST).date()
    if os.environ.get("ILDO_TODAY"):
        today = datetime.date.fromisoformat(os.environ["ILDO_TODAY"])
    try:
        news_rows, event_rows = load()
    except Exception as ex:
        print(f"시트를 읽지 못해 페이지를 바꾸지 않습니다: {ex}")
        return 1
    news, events = parse_news(news_rows), parse_events(event_rows)
    if not news and not events:
        print("소식과 행사가 하나도 읽히지 않아 페이지를 바꾸지 않습니다.")
        return 1
    page = render(news, events, today)
    out = ROOT / "news.html"
    if out.exists() and out.read_text(encoding="utf-8") == page:
        print("변경 없음")
        return 0
    out.write_text(page, encoding="utf-8")
    update_sitemap(today)
    print(f"소식 {len(news)}건, 행사 {len(events)}건 반영 ({today})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
