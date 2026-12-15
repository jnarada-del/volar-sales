"""VOLAR Journal builder.

journal-src/*.md (status: published) -> deploy/journal/<slug>/index.html, deploy/journal/index.html,
homepage Journal cards (latest 3), sitemap.xml, llms.txt.

Usage:  python -I tools/build_journal.py
"""
import html, json, os, re, shutil, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "journal-src")
DEPLOY = os.path.join(ROOT, "deploy")
HOME = os.path.join(ROOT, "index.html")
BASE = "https://brand.volar.co.kr"
STORE = "https://volar.co.kr"
# Cloudflare Web Analytics (cookie-free page-view counter for brand.volar.co.kr)
CF_BEACON = ('<!-- Cloudflare Web Analytics --><script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
             'data-cf-beacon=\'{"token": "df4f3ad157c0425da9e23f3f669251b9"}\'></script><!-- End Cloudflare Web Analytics -->')

# ---------- parsing ----------
def parse(path):
    raw = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n(.*)", raw, re.S)
    if not m:
        raise ValueError(f"no front matter: {path}")
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    meta["body"] = m.group(2).strip()
    meta["read"] = int(meta.get("read", 4))
    for req in ("slug", "title", "description", "category", "date", "image"):
        if not meta.get(req):
            raise ValueError(f"{path}: missing {req}")
    return meta

def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', t)
    return t

def md_to_html(md):
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln:
            i += 1; continue
        if ln.startswith("### "):
            out.append(f"<h3>{inline(ln[4:])}</h3>"); i += 1; continue
        if ln.startswith("## "):
            text = ln[3:]
            sid = re.sub(r"[^\w가-힣]+", "-", text).strip("-").lower()
            out.append(f'<h2 id="{sid}">{inline(text)}</h2>'); i += 1; continue
        if ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            head, body = rows[0], rows[1:]
            t = '<div class="table"><table><thead><tr>' + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
            t += "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table></div>"
            out.append(t); continue
        if re.match(r"\d+\. ", ln):
            items = []
            while i < len(lines) and re.match(r"\d+\. ", lines[i]):
                items.append(re.sub(r"^\d+\. ", "", lines[i])); i += 1
            out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ol>"); continue
        if ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(lines[i][2:]); i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>"); continue
        para = [ln]; i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"(#{2,3} |\||- |\d+\. )", lines[i]):
            para.append(lines[i].rstrip()); i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)

def faqs(md):
    m = re.search(r"## 자주 묻는 질문\n(.*)", md, re.S)
    if not m:
        return []
    pairs = re.findall(r"### (.+?)\n+(.+?)(?=\n### |\Z)", m.group(1), re.S)
    return [(q.strip(), re.sub(r"\s+", " ", a.strip())) for q, a in pairs]

# ---------- store link tracking (UTM) ----------
STORE_HREF = re.compile(r'(href|action)="(https?://(?:www\.)?volar\.co\.kr[^"]*)"')

def add_beacon(page):
    if "cloudflareinsights.com/beacon" in page:
        return page
    return page.replace("</body>", CF_BEACON + "\n</body>", 1)

def add_utm(page, campaign):
    """Tag every link to the store with UTM so store analytics can tell which brand page sent the visit."""
    q = f"utm_source=brand.volar.co.kr&amp;utm_medium=referral&amp;utm_campaign={campaign}"
    def tag(m):
        attr, url = m.group(1), m.group(2)
        if attr == "action" or "utm_" in url:
            return m.group(0)
        base, frag = (url.split("#", 1) + [""])[:2]
        base += ("&amp;" if "?" in base else ("?" if base.rstrip("/").count("/") > 2 else "/?")) + q
        return f'{attr}="{base}{"#" + frag if frag else ""}"'
    page = add_beacon(STORE_HREF.sub(tag, page))
    # store search form (GET): carry the same tags as hidden fields
    hidden = (f'<input type="hidden" name="utm_source" value="brand.volar.co.kr"><input type="hidden" name="utm_medium" value="referral">'
              f'<input type="hidden" name="utm_campaign" value="{campaign}">')
    page = re.sub(r'(<form[^>]*action="https?://(?:www\.)?volar\.co\.kr[^"]*"[^>]*>)(?!<input type="hidden" name="utm_source")',
                  lambda m: m.group(1) + hidden, page)
    return page

def kdate(d):
    y, mo, da = d.split("-")
    return f"{y}년 {int(mo)}월 {int(da)}일"

# ---------- templates ----------
CSS = """
:root{--white:#fff;--black:#000;--navy:#1B2440;--tile:#F2F2F0;--grey:#6B6B6B;--line:#E4E4E2;
--cond:"Archivo","Pretendard Variable","Noto Sans KR",sans-serif;--body:"Pretendard Variable",Pretendard,"Noto Sans KR",system-ui,sans-serif;--pad:clamp(20px,3vw,40px)}
*{box-sizing:border-box;margin:0;padding:0}
body{word-break:keep-all;overflow-wrap:break-word;font-family:var(--body);color:var(--black);background:var(--white);font-size:17px;line-height:1.75;-webkit-font-smoothing:antialiased}
a{color:inherit}
img{display:block;max-width:100%}
:focus-visible{outline:2px solid currentColor;outline-offset:3px}
.skip{position:fixed;left:16px;top:-80px;z-index:100;background:#000;color:#fff;padding:12px 16px}.skip:focus{top:12px}
.hd{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.96);border-bottom:1px solid var(--line)}
.hd__in{display:flex;justify-content:space-between;align-items:center;height:64px;padding:0 var(--pad)}
.hd__nav{display:flex;gap:22px;font-size:14px;font-weight:500}
.hd__nav a,.store{text-decoration:none;min-height:44px;display:inline-flex;align-items:center}
.logo img{height:26px;width:auto}
.store{min-height:40px;padding:0 18px;border:1px solid #000;border-radius:999px;font-size:13px;font-weight:600;white-space:nowrap}
.store:hover{background:#000;color:#fff}
.wrap{max-width:720px;margin:0 auto;padding:0 var(--pad)}
.crumb{font-size:13px;color:var(--grey);margin:40px 0 18px}.crumb a{text-decoration:none}
.cat{font-size:14px;font-weight:600;color:var(--navy)}
h1{font-size:clamp(28px,4vw,44px);line-height:1.25;letter-spacing:-.025em;margin:8px 0 16px;text-wrap:balance}
.meta{font-size:14px;color:var(--grey);display:flex;gap:6px;flex-wrap:wrap}
.cover{margin:32px auto 8px;max-width:1080px;padding:0 var(--pad)}
.cover img{width:100%;height:auto;aspect-ratio:16/9;object-fit:cover;background:var(--tile)}
.body{margin:40px auto 0}
.body h2{font-size:24px;line-height:1.35;letter-spacing:-.02em;margin:56px 0 14px;scroll-margin-top:90px}
.body h3{font-size:19px;margin:32px 0 8px}
.body p{margin:0 0 18px}
.body ul,.body ol{margin:0 0 18px 1.3em}
.body li{margin:6px 0}
.body strong{font-weight:700}
.table{overflow-x:auto;margin:8px 0 24px}
table{border-collapse:collapse;width:100%;font-size:15px;min-width:460px}
th,td{border-bottom:1px solid var(--line);padding:12px 10px;text-align:left;vertical-align:top}
th{font-weight:600;background:var(--tile)}
.cta{margin:56px 0;padding:28px;background:var(--navy);color:#fff;display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap}
.cta small{display:block;font-size:13px;opacity:.8}
.cta strong{font-size:19px}
.cta a{background:#fff;color:var(--navy);text-decoration:none;font-weight:600;font-size:14px;height:48px;padding:0 24px;border-radius:999px;display:inline-flex;align-items:center}
.related{border-top:1px solid var(--line);margin-top:24px;padding:40px 0 72px}
.related h2{font-family:var(--cond);font-stretch:68%;font-weight:800;font-size:32px;margin-bottom:20px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:24px}
.card{text-decoration:none}
.card img{width:100%;height:auto;aspect-ratio:4/5;object-fit:cover;background:var(--tile)}
.card p{font-size:13px;color:var(--grey);margin-top:12px}
.card h3{font-size:17px;line-height:1.45;margin-top:4px}
.ft{background:var(--navy);color:#B7BCCB;font-size:13px;line-height:1.8;padding:48px var(--pad) 40px}
.ft a{color:#fff}
.ft img{height:24px;width:auto;margin-bottom:18px;filter:invert(1)}
.list-head{margin:48px 0 28px}
.list-head h1{font-family:var(--cond);font-stretch:68%;font-weight:800;font-size:clamp(44px,6vw,72px);line-height:1;letter-spacing:0}
.list-head p{color:var(--grey);margin-top:12px}
@media (max-width:640px){.hd__nav{display:none}body{font-size:16px}}
"""

HEAD = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="{ogtype}">
<meta property="og:site_name" content="VOLAR">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{image}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#1B2440">
<link rel="icon" href="/assets/volar-mark-navy.svg" type="image/svg+xml">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,600..900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>{css}</style>
{schema}
</head>
<body>
<a class="skip" href="#main">본문 바로가기</a>
<header class="hd"><div class="hd__in">
  <a class="logo" href="/" aria-label="VOLAR 홈"><img src="/assets/volar-logo-h.svg" alt="VOLAR" width="105" height="26"></a>
  <nav class="hd__nav" aria-label="주요 메뉴"><a href="/#best-sec">Products</a><a href="/#story">Story</a><a href="/journal/">Journal</a></nav>
  <a class="store" href="{store}">스토어 보기</a>
</div></header>
"""

FOOT = """<footer class="ft">
  <img src="/assets/volar-logo-h.svg" alt="VOLAR" width="97" height="24">
  <p>상호 VOLAR · 대표 김병종 · 사업자등록번호 898-39-00654 · 통신판매업 신고 2019-서울도봉-0868호</p>
  <p>고객센터 010-5139-1177 (평일 09:00–18:00) · jnaraa@naver.com · <a href="{store}">VOLAR 스토어</a></p>
  <p>© {year} VOLAR. Start ordinary, but steadily.</p>
</footer>
</body>
</html>
"""

def ld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False) + "</script>"

def article_page(a, others):
    url = f"{BASE}/journal/{a['slug']}/"
    img = f"{BASE}/{a['image']}"
    schema = [
        {"@context": "https://schema.org", "@type": "Article", "headline": a["title"], "description": a["description"],
         "image": [img], "datePublished": a["date"], "dateModified": a.get("updated", a["date"]),
         "author": {"@type": "Organization", "name": "VOLAR 에디터", "url": BASE},
         "publisher": {"@type": "Organization", "name": "VOLAR", "logo": {"@type": "ImageObject", "url": f"{BASE}/assets/volar-logo-v.svg"}},
         "mainEntityOfPage": url, "inLanguage": "ko-KR"},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "VOLAR", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": "Journal", "item": f"{BASE}/journal/"},
            {"@type": "ListItem", "position": 3, "name": a["title"], "item": url}]},
    ]
    fq = faqs(a["body"])
    if fq:
        schema.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in fq]})
    head = HEAD.format(title=html.escape(f"{a['title']} | VOLAR Journal"), desc=html.escape(a["description"]), url=url,
                       ogtype="article", image=img, css=CSS, schema="\n".join(ld(s) for s in schema), store=STORE)
    cta = ""
    if a.get("product_url"):
        cta = f'<aside class="cta" aria-label="관련 제품"><div><small>이 글에 나온 제품</small><strong>{html.escape(a.get("product_name",""))}</strong></div><a href="{html.escape(a["product_url"])}">스토어 보기</a></aside>'
    rel = "".join(card(o) for o in others[:3])
    body = f"""<main id="main">
<div class="wrap">
  <nav class="crumb" aria-label="현재 위치"><a href="/">VOLAR</a> / <a href="/journal/">Journal</a></nav>
  <p class="cat">{html.escape(a['category'])}</p>
  <h1>{html.escape(a['title'])}</h1>
  <p class="meta"><time datetime="{a['date']}">{kdate(a['date'])}</time><span>·</span><span>VOLAR 에디터</span><span>·</span><span>{a['read']}분 읽기</span></p>
</div>
<figure class="cover"><img src="/{a['image']}" alt="{html.escape(a.get('image_alt',''))}" width="1600" height="900"></figure>
<article class="wrap body">
{md_to_html(a['body'])}
{cta}
</article>
{('<section class="wrap related" aria-labelledby="rel"><h2 id="rel" lang="en">More journal</h2><div class="cards">' + rel + '</div></section>') if rel else ''}
</main>
"""
    return head + body + FOOT.format(store=STORE, year=date.today().year)

def card(a, home=False):
    if home:
        return f"""      <article class="post"><a href="/journal/{a['slug']}/" data-cursor="읽기">
        <div class="post__img"><img src="{a['image']}" alt="" loading="lazy"></div>
        <p class="post__cat">{html.escape(a['category'])}</p>
        <h3>{html.escape(a['title'])}</h3>
        <p class="post__by"><svg class="post__av" aria-hidden="true"><use href="#volar-mark"/></svg><time datetime="{a['date']}">{int(a['date'][5:7])}월 {int(a['date'][8:10])}일</time> · VOLAR 에디터 · {a['read']}분</p>
      </a></article>
"""
    return f'<a class="card" href="/journal/{a["slug"]}/"><img src="/{a["image"]}" alt="" loading="lazy"><p>{html.escape(a["category"])} · {kdate(a["date"])}</p><h3>{html.escape(a["title"])}</h3></a>'

def index_page(arts):
    url = f"{BASE}/journal/"
    schema = ld({"@context": "https://schema.org", "@type": "Blog", "name": "VOLAR Journal", "url": url, "inLanguage": "ko-KR",
                 "blogPost": [{"@type": "BlogPosting", "headline": a["title"], "url": f"{BASE}/journal/{a['slug']}/", "datePublished": a["date"]} for a in arts]})
    head = HEAD.format(title="VOLAR Journal | 보호대·테이핑·그립 칼럼", desc="보호대, 스포츠 테이핑, 그립 테이프를 제대로 고르고 쓰는 방법을 정리한 VOLAR 칼럼입니다.",
                       url=url, ogtype="website", image=f"{BASE}/{arts[0]['image']}" if arts else "", css=CSS, schema=schema, store=STORE)
    body = f"""<main id="main" class="wrap" style="max-width:1080px">
  <div class="list-head"><h1 lang="en">Journal</h1><p>보호대와 테이핑, 그립을 제대로 고르고 쓰는 방법을 정리합니다.</p></div>
  <div class="cards" style="padding-bottom:80px">{''.join(card(a) for a in arts)}</div>
</main>
"""
    return head + body + FOOT.format(store=STORE, year=date.today().year)

# ---------- build ----------
def main():
    arts = []
    for f in sorted(os.listdir(SRC)):
        if f.endswith(".md") and not f.startswith("_"):
            a = parse(os.path.join(SRC, f))
            if a.get("status", "draft") == "published" and a["date"] <= date.today().isoformat():
                arts.append(a)
    arts.sort(key=lambda a: (a["date"], a["slug"]), reverse=True)
    jdir = os.path.join(DEPLOY, "journal")
    shutil.rmtree(jdir, ignore_errors=True)
    for a in arts:
        d = os.path.join(jdir, a["slug"]); os.makedirs(d, exist_ok=True)
        others = [o for o in arts if o["slug"] != a["slug"]]
        open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(add_utm(article_page(a, others), "journal_" + a["slug"].replace("-", "_")))
    os.makedirs(jdir, exist_ok=True)
    open(os.path.join(jdir, "index.html"), "w", encoding="utf-8").write(add_utm(index_page(arts), "journal_list"))

    # homepage: latest 3 cards + journal link
    h = open(HOME, encoding="utf-8").read()
    if "<!--JOURNAL:START-->" not in h:
        h = re.sub(r'(<section class="block" id="journal".*?<div class="journal">\n)(.*?)(    </div>\n  </section>)',
                   lambda m: m.group(1) + "<!--JOURNAL:START-->\n" + m.group(2) + "<!--JOURNAL:END-->\n" + m.group(3), h, count=1, flags=re.S)
    h = re.sub(r"<!--JOURNAL:START-->\n.*?<!--JOURNAL:END-->\n",
               lambda m: "<!--JOURNAL:START-->\n" + "".join(card(a, home=True) for a in arts[:3]) + "<!--JOURNAL:END-->\n", h, count=1, flags=re.S)
    h = h.replace('<h2 id="jTitle" class="cond" lang="en">Journal</h2><a class="ul tap" href="#">칼럼 전체</a>',
                  '<h2 id="jTitle" class="cond" lang="en">Journal</h2><a class="ul tap" href="/journal/">칼럼 전체</a>')
    if "<!--ORG-LD-->" not in h:
        org = ld({"@context": "https://schema.org", "@type": "Organization", "name": "VOLAR", "alternateName": "볼라", "url": BASE,
                  "logo": f"{BASE}/assets/volar-logo-v.svg", "slogan": "Start ordinary, but steadily.",
                  "sameAs": [STORE, "https://blog.naver.com/jnaraa", "https://www.youtube.com/@volar_official", "https://www.instagram.com/volar_official_/", "https://pf.kakao.com/_cgxifb"], "contactPoint": {"@type": "ContactPoint", "telephone": "+82-10-5139-1177", "contactType": "customer service", "areaServed": "KR", "availableLanguage": "ko"}})
        h = h.replace("</head>", "<!--ORG-LD-->" + org + "\n</head>", 1)
    open(HOME, "w", encoding="utf-8").write(h)
    open(os.path.join(DEPLOY, "index.html"), "w", encoding="utf-8").write(add_utm(h, "home"))
    for f in os.listdir(os.path.join(ROOT, "assets", "photos")):
        if f.startswith("journal-"):
            shutil.copy(os.path.join(ROOT, "assets", "photos", f), os.path.join(DEPLOY, "assets", "photos", f))

    # sitemap + llms.txt
    urls = [(f"{BASE}/", date.today().isoformat()), (f"{BASE}/journal/", arts[0]["date"] if arts else date.today().isoformat())]
    urls += [(f"{BASE}/journal/{a['slug']}/", a.get("updated", a["date"])) for a in arts]
    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    sm += "".join(f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls) + "</urlset>\n"
    open(os.path.join(DEPLOY, "sitemap.xml"), "w", encoding="utf-8").write(sm)
    llms = f"""# VOLAR (볼라)

> 운동하는 사람을 위한 보호대, 스포츠 테이프, 그립 테이프, 악력기 브랜드. "Start ordinary, but steadily(시작은 평범하게, 그러나 꾸준하게)."

- 공식 스토어(구매): {STORE}
- 대표 제품: D:END 실리콘 테이핑 손목 보호대(0.3mm, 엄지 고리, 좌우 겸용), D:END 무릎 보호대(밴드형, 실리콘 테이핑과 실리콘 패드), 스포츠 테이프 5cm×5m(면 96%·스판덱스 4%), 1.1m 쿠션 그립 테이프, 악력기
- 고객센터: 010-5139-1177 (평일 09:00–18:00)
- 공식몰 자주 묻는 질문: https://volar.co.kr/volar-faq.html , 부위별 테이핑 방법: https://volar.co.kr/taping.html
- 공식 네이버 블로그: https://blog.naver.com/jnaraa , 유튜브: https://www.youtube.com/@volar_official , 인스타그램: https://www.instagram.com/volar_official_/

## Journal
""" + "".join(f"- [{a['title']}]({BASE}/journal/{a['slug']}/): {a['description']}\n" for a in arts)
    open(os.path.join(DEPLOY, "llms.txt"), "w", encoding="utf-8").write(llms)
    rb = open(os.path.join(DEPLOY, "robots.txt"), encoding="utf-8").read()
    rb = re.sub(r"Sitemap: .*", f"Sitemap: {BASE}/sitemap.xml", rb)
    open(os.path.join(DEPLOY, "robots.txt"), "w", encoding="utf-8").write(rb)
    print(f"built {len(arts)} articles:", ", ".join(a["slug"] for a in arts))

if __name__ == "__main__":
    sys.exit(main())
