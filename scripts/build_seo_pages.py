#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gwangju-grant-guide /jobs/ SEO 페이지 빌더 (2027-01-03).

`jobs/index.html` 의 공고 카드(details.job 3줄 요약 카드)를 유일한 원본으로 읽어
  1) 구별·테마별 전용 랜딩 7개   jobs/{bukgu,gwangsan,seogu,namgu,donggu,senior,jeonnam}.html
  2) 개별 공고 상세 페이지        jobs/p/{slug}.html  (+ JobPosting JSON-LD, 확인된 값만)
  3) jobs/index.html              카드마다 '상세 보기 →' 링크, 상단 랜딩 내비, SEO 메타
  4) sitemap.xml                  랜딩·개별 페이지 추가, noindex privacy.html 제외
를 다시 만든다. 다시 돌려도 결과가 같다(멱등).

사용법 (저장소 루트에서):
    python3 scripts/build_seo_pages.py
    python3 scripts/build_seo_pages.py --dry-run     # 쓰지 않고 바뀔 내용만 확인
    python3 scripts/build_seo_pages.py --lastmod 2027-01-03

`🏛️ 광주 공고 전수 감시` 가 jobs/index.html 카드를 갱신한 뒤 그대로 한 번 돌리면 된다.
"""
from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import html
import json
import re
import sys
from pathlib import Path

try:
    import lxml.html as LH
except ImportError:  # pragma: no cover
    sys.stderr.write("lxml 이 필요합니다: pip install lxml\n")
    raise

BASE = "https://jdstr86.github.io/gwangju-grant-guide"
KST = datetime.timezone(datetime.timedelta(hours=9))

# ---------------------------------------------------------------------------
# 지역 영문 슬러그 · 주소
# ---------------------------------------------------------------------------
REGION_EN = {
    "북구": "bukgu", "광산구": "gwangsan", "서구": "seogu", "남구": "namgu", "동구": "donggu",
    "광주시": "gwangju", "광주": "gwangju", "전남": "jeonnam", "전국": "nation",
    "순천": "suncheon", "장성": "jangseong", "나주": "naju", "담양": "damyang", "곡성": "gokseong",
    "무안": "muan", "영암": "yeongam", "목포": "mokpo", "여수": "yeosu", "해남": "haenam",
    "화순": "hwasun", "함평": "hampyeong", "보성": "boseong", "고흥": "goheung", "구례": "gurye",
    "광양": "gwangyang", "신안": "sinan", "진도": "jindo", "완도": "wando", "강진": "gangjin",
    "영광": "yeonggwang",
}
GWANGJU_DISTRICTS = ["북구", "광산구", "서구", "남구", "동구"]
JEONNAM_CITY_SUFFIX = {
    "순천": "시", "목포": "시", "여수": "시", "나주": "시", "광양": "시",
    "장성": "군", "담양": "군", "곡성": "군", "무안": "군", "영암": "군", "해남": "군",
    "화순": "군", "함평": "군", "보성": "군", "고흥": "군", "구례": "군", "신안": "군",
    "진도": "군", "완도": "군", "강진": "군", "영광": "군",
}
DISTRICT_LANDING = {
    "북구": "bukgu.html", "광산구": "gwangsan.html", "서구": "seogu.html",
    "남구": "namgu.html", "동구": "donggu.html",
}

# ---------------------------------------------------------------------------
# 랜딩 7개 정의
# ---------------------------------------------------------------------------
LANDING_ORDER = ["bukgu", "gwangsan", "seogu", "namgu", "donggu", "senior", "jeonnam"]

LANDINGS = {
    "bukgu": {
        "name": "북구", "nav": "북구",
        "h1": "북구 일자리 공고 — 기간제 채용·공공근로",
        "doc_title": "2027 북구 일자리·기간제 채용·공공근로 공고 ({n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 광주 북구 기간제 채용·공공근로·행정업무보조 일자리 공고 {n}건을 마감 빠른 순으로 정리했어요. 급여·모집인원·자격조건·접수방법과 원문 공고 링크까지 한눈에 확인하세요.",
        "lead": "광주광역시 북구에서 지금 접수 중인 기간제 채용·공공근로·어르신 일자리 공고 {n}건을 마감 빠른 순으로 모았어요. 카드를 누르면 급여·자격조건·접수방법이 펼쳐지고, 상세 보기에서 공고별 전체 내용을 따로 볼 수 있어요.",
        "crumb": "북구 일자리 공고",
    },
    "gwangsan": {
        "name": "광산구", "nav": "광산구",
        "h1": "광산구 일자리 공고 — 기간제 채용·공공근로",
        "doc_title": "2027 광산구 일자리·기간제 채용·공공근로 공고 ({n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 광주 광산구 기간제 채용·공공근로·행정업무보조 일자리 공고 {n}건을 마감 빠른 순으로 정리했어요. 급여·모집인원·자격조건·접수방법과 원문 공고 링크까지 한눈에 확인하세요.",
        "lead": "광주광역시 광산구에서 지금 접수 중인 기간제 채용·공공근로·어르신 일자리 공고 {n}건을 마감 빠른 순으로 모았어요. 카드를 누르면 급여·자격조건·접수방법이 펼쳐지고, 상세 보기에서 공고별 전체 내용을 따로 볼 수 있어요.",
        "crumb": "광산구 일자리 공고",
    },
    "seogu": {
        "name": "서구", "nav": "서구",
        "h1": "서구 일자리 공고 — 기간제 채용·공공근로",
        "doc_title": "2027 서구 일자리·기간제 채용·공공근로 공고 ({n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 광주 서구 기간제 채용·공공근로·행정업무보조 일자리 공고 {n}건을 마감 빠른 순으로 정리했어요. 급여·모집인원·자격조건·접수방법과 원문 공고 링크까지 한눈에 확인하세요.",
        "lead": "광주광역시 서구에서 지금 접수 중인 기간제 채용·공공근로·어르신 일자리 공고 {n}건을 마감 빠른 순으로 모았어요. 카드를 누르면 급여·자격조건·접수방법이 펼쳐지고, 상세 보기에서 공고별 전체 내용을 따로 볼 수 있어요.",
        "crumb": "서구 일자리 공고",
    },
    "namgu": {
        "name": "남구", "nav": "남구",
        "h1": "남구 일자리 공고 — 기간제 채용·공공근로",
        "doc_title": "2027 남구 일자리·기간제 채용·공공근로 공고 ({n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 광주 남구 기간제 채용·공공근로·행정업무보조 일자리 공고 {n}건을 마감 빠른 순으로 정리했어요. 급여·모집인원·자격조건·접수방법과 원문 공고 링크까지 한눈에 확인하세요.",
        "lead": "광주광역시 남구에서 지금 접수 중인 기간제 채용·공공근로·어르신 일자리 공고 {n}건을 마감 빠른 순으로 모았어요. 카드를 누르면 급여·자격조건·접수방법이 펼쳐지고, 상세 보기에서 공고별 전체 내용을 따로 볼 수 있어요.",
        "crumb": "남구 일자리 공고",
    },
    "donggu": {
        "name": "동구", "nav": "동구",
        "h1": "동구 일자리 공고 — 기간제 채용·공공근로",
        "doc_title": "2027 동구 일자리·기간제 채용·공공근로 공고 ({n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 광주 동구 기간제 채용·공공근로·행정업무보조 일자리 공고 {n}건을 마감 빠른 순으로 정리했어요. 급여·모집인원·자격조건·접수방법과 원문 공고 링크까지 한눈에 확인하세요.",
        "lead": "광주광역시 동구에서 지금 접수 중인 기간제 채용·공공근로·어르신 일자리 공고 {n}건을 마감 빠른 순으로 모았어요. 카드를 누르면 급여·자격조건·접수방법이 펼쳐지고, 상세 보기에서 공고별 전체 내용을 따로 볼 수 있어요.",
        "crumb": "동구 일자리 공고",
    },
    "senior": {
        "name": "어르신 일자리", "nav": "👴 어르신",
        "h1": "광주 어르신·노인·시니어 일자리 공고 (60·65·70세+)",
        "doc_title": "2027 광주 어르신·노인·시니어 일자리 공고 (60·65·70세+ {n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 광주 5개 구와 전남 근교에서 60대·65세·70세 이상 어르신(시니어)이 지원할 수 있는 기간제 채용·공공근로·노인일자리 공고 {n}건을 마감 빠른 순으로 모았어요.",
        "lead": "원문 공고문의 나이 조건을 확인해서 만 60세 이상·65세 이상·70세 이상 또는 연령 제한 없음으로 지원할 수 있는 어르신(시니어) 일자리 공고 {n}건만 골라 마감 빠른 순으로 모았어요. 나이 조건이 '공고문 확인'인 공고는 여기에 넣지 않았으니 지원 전에 원문에서 한 번 더 확인하세요.",
        "crumb": "광주 어르신 일자리 공고",
    },
    "jeonnam": {
        "name": "전남 근교 일자리", "nav": "전남 근교",
        "h1": "전남 근교 일자리 공고 — 기간제 채용·공공근로",
        "doc_title": "2027 전남 근교 일자리·기간제 채용·공공근로 공고 (나주·장성·화순·담양·순천·목포·여수 {n}건) | 광주 사장님 지원금 길잡이",
        "desc": "2027년 전남 근교(나주·장성·화순·담양·곡성·순천·목포·여수·해남·함평 등) 기간제 채용·공공근로 일자리 공고 {n}건을 마감 빠른 순으로 정리했어요. 급여·모집인원·자격조건·접수방법과 원문 링크까지 한눈에 확인하세요.",
        "lead": "광주에서 출퇴근할 수 있는 전남 근교(나주·장성·화순·담양·곡성·순천·목포·여수·해남·함평 등)의 기간제 채용·공공근로 일자리 공고 {n}건을 마감 빠른 순으로 모았어요. 카드를 누르면 급여·자격조건·접수방법이 펼쳐지고, 상세 보기에서 공고별 전체 내용을 따로 볼 수 있어요.",
        "crumb": "전남 근교 일자리 공고",
    },
}

# ---------------------------------------------------------------------------
# CSS (jobs/index.html 의 <style> 을 그대로 재사용 + 전용 페이지용 최소 추가)
# ---------------------------------------------------------------------------
EXTRA_CSS = """
/* SEO_PAGES_CSS_START */
.lead{margin:12px 0 0;font-size:17px;line-height:1.65;color:var(--sub)}
.lpnav{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 0}
.lpnav a{display:inline-flex;align-items:center;gap:5px;min-height:44px;padding:4px 13px;border-radius:999px;background:#fff;border:2px solid #cfc8ba;color:var(--ink);font-size:15.5px;font-weight:800;text-decoration:none;white-space:nowrap}
.lpnav a .cnt{font-size:12.5px;font-weight:800;opacity:.7}
.lpnav a[aria-current="page"]{background:var(--main);border-color:var(--main);color:#fff}
.crumb{margin:12px 0 0;font-size:13.5px;color:var(--sub);line-height:1.6}
.crumb a{color:var(--main)}
.dpanel{background:var(--card);border:1.5px solid var(--line);border-radius:16px;padding:12px;margin:12px 0 0}
.dpanel h2{font-size:17px;margin:0 0 8px}
.smallnote{font-size:13.5px;color:var(--sub);line-height:1.65;margin:12px 0 0}
.backlinks{display:flex;flex-wrap:wrap;gap:8px;margin:0}
.backlinks a{display:inline-flex;align-items:center;min-height:44px;padding:4px 13px;border-radius:999px;background:var(--soft);border:1.5px solid #b9dfd0;color:var(--main);font-size:15px;font-weight:800;text-decoration:none;white-space:nowrap}
/* SEO_PAGES_CSS_END */
"""

GA4 = """<!-- Google Analytics 4 (GA4) -->
<script async src="https://www.googletagmanager.com/gtag/js?id=G-Y4NQ6HPEVG"></script>
<script>
window.dataLayer=window.dataLayer||[];
function gtag(){dataLayer.push(arguments);}
gtag('js',new Date());
gtag('config','G-Y4NQ6HPEVG');
</script>"""

ADSENSE = """<!-- Google AdSense -->
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8021081558049372" crossorigin="anonymous"></script>"""

# 개별 상세 페이지(jobs/p/*.html)에만 AdSense 승인 전까지 스크립트를 끈다.
# 승인 후에는 여기를 True 로 바꾸고 스크립트를 한 번 돌리면 97개 전부 복원된다.
# 홈(/), /jobs/, 랜딩 7개(jobs/*.html), 해설(guides/), 신뢰 페이지는 이 값과 무관하게 유지.
ADSENSE_ON_DETAIL = False


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def txt(el) -> str:
    return norm(el.text_content())


def has_cls(cls: str) -> str:
    """XPath predicate: class 토큰 정확 일치 (jtop이 jt에 걸리지 않게)."""
    return f'contains(concat(" ", normalize-space(@class), " "), " {cls} ")'


def jsonld_script(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return '<script type="application/ld+json">' + raw + "</script>"


def parse_deadline(dd_title: str):
    """dd title `마감: 2027.1.4(월) 15:00 마감` → dict(desc, iso, short, date) or desc only."""
    desc = re.sub(r"^\s*마감\s*:\s*", "", dd_title or "").strip()
    m = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})\([^)]*\)(?:\s*(\d{1,2}):(\d{2}))?", desc)
    if not m:
        short = "모집중" if "모집중" in desc else ("공고문 확인" if "공고문 확인" in desc or not desc else desc[:16])
        return {"desc": desc or "공고문 확인", "iso": None, "short": short, "date": None}
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh, mi = m.group(4), m.group(5)
    short = f"{mo:02d}/{d:02d}"
    if hh is not None:
        dt = datetime.datetime(y, mo, d) + datetime.timedelta(hours=int(hh), minutes=int(mi))
        iso = dt.strftime("%Y-%m-%dT%H:%M:%S") + "+09:00"
    else:
        iso = f"{y:04d}-{mo:02d}-{d:02d}"
    return {"desc": desc, "iso": iso, "short": short, "date": f"{y:04d}-{mo:02d}-{d:02d}"}


def parse_org(org_row: str) -> str:
    s = (org_row or "").strip()
    s = re.split(r"\s+·\s+", s)[0].strip()
    s = re.split(r"\s+\(", s)[0].strip()
    return s or "기관"


def parse_count(jcnt: str, recruit_row: str) -> str:
    for src in (jcnt, recruit_row):
        if not src:
            continue
        m = re.search(r"(\d+)\s*명", src)
        if m:
            return f"{m.group(1)}명"
    return "인원 확인"


def parse_salary(pay: str):
    p = (pay or "").strip()
    rules = [
        (r"^(?:시급|시간당)\s+([\d,]+)원$", "HOUR"),
        (r"^일(?:급)?\s+([\d,]+)원$", "DAY"),
        (r"^주(?:급)?\s+([\d,]+)원$", "WEEK"),
        (r"^월(?:급|급여)?\s+([\d,]+)원$", "MONTH"),
        (r"^연(?:봉|간)?\s+([\d,]+)원$", "YEAR"),
    ]
    for pat, unit in rules:
        m = re.match(pat, p)
        if m:
            try:
                v = int(m.group(1).replace(",", ""))
            except ValueError:
                return None
            if 1000 <= v <= 10 ** 9:
                return {
                    "@type": "MonetaryAmount",
                    "currency": "KRW",
                    "value": {"@type": "QuantitativeValue", "value": v, "unitText": unit},
                }
    return None


def parse_employment_type(posting_title: str, pay_row: str):
    blob = f"{posting_title} {pay_row}"
    if "인턴" in blob:
        return "INTERN"
    if "시간제" in blob or "단시간" in blob:
        return "PART_TIME"
    if "기간제" in blob:
        return "TEMPORARY"
    if "계약직" in blob:
        return "CONTRACTOR"
    if "정규직" in blob:
        return "FULL_TIME"
    if "무기계약" in blob:
        return "FULL_TIME"
    return None


def job_location(cat: str, region_token: str):
    addr = {"@type": "PostalAddress", "addressCountry": "KR"}
    if cat == "nation" or region_token == "전국":
        return {"@type": "Place", "address": addr}
    if region_token in GWANGJU_DISTRICTS:
        addr["addressRegion"] = "전남광주통합특별시"
        addr["addressLocality"] = region_token
    elif region_token == "광주시":
        addr["addressRegion"] = "전남광주통합특별시"
    elif region_token in JEONNAM_CITY_SUFFIX:
        addr["addressRegion"] = "전라남도"
        addr["addressLocality"] = region_token + JEONNAM_CITY_SUFFIX[region_token]
    elif region_token == "전남":
        addr["addressRegion"] = "전라남도"
    return {"@type": "Place", "address": addr}


# ---------------------------------------------------------------------------
# 카드 파싱
# ---------------------------------------------------------------------------
def parse_cards(raw_html: str):
    doc = LH.fromstring(raw_html)
    cards = doc.xpath('//details[@class="job"]')
    out = []
    for idx, card in enumerate(cards):
        summary = card.xpath("./summary")[0]
        jtop = summary.xpath(f'.//*[{has_cls("jtop")}]')[0]
        dd_el = jtop.xpath(f'.//span[{has_cls("dd")}]')[0]
        dd_title = dd_el.get("title") or ""
        rg_el = jtop.xpath(f'.//span[{has_cls("rg")}]')[0]
        rg = txt(rg_el)
        idx_el = jtop.xpath(f'.//span[{has_cls("idxb")}]')
        jt = summary.xpath(f'.//span[{has_cls("jt")}]')[0]
        jcnt_els = jt.xpath(f'.//span[{has_cls("jcnt")}]')
        jcnt = txt(jcnt_els[0]) if jcnt_els else ""
        full_title = txt(jt)
        posting_title = full_title
        if jcnt and posting_title.endswith(jcnt):
            posting_title = posting_title[: -len(jcnt)].strip()
        jpay_el = summary.xpath(f'.//span[{has_cls("jpay")}]')[0]
        pay = norm("".join(jpay_el.xpath("./text()")))

        rows = {}
        for r in card.xpath(f'.//div[{has_cls("drow")}]'):
            dks = r.xpath(f'./span[{has_cls("dk")}]')
            dvs = r.xpath(f'./span[{has_cls("dv")}]')
            if dks and dvs:
                rows[txt(dks[0])] = txt(dvs[0])

        ca = card.xpath(f'.//div[{has_cls("caution")}]')
        caution, caution_head = "", ""
        if ca:
            p = ca[0].xpath("./p")
            b = ca[0].xpath("./b")
            caution = txt(p[0]) if p else ""
            caution_head = txt(b[0]) if b else ""
        orig = card.xpath(f'.//a[{has_cls("orig")}]')
        orig_href = orig[0].get("href") if orig else ""
        orig_text = txt(orig[0]) if orig else "원문 공고 보기 →"
        mp = card.xpath(f'.//a[{has_cls("maplink")}]')
        map_href = mp[0].get("href") if mp else ""

        cat = card.get("data-cat") or "gwangju"
        g = card.get("data-g") or ""
        senior = card.get("data-senior") or ""
        age = card.get("data-age") or ""
        code = card.get("data-code") or ""
        region_token = rg.split(" · ")[0].strip() if rg else g
        dl = parse_deadline(dd_title)
        count_display = parse_count(jcnt, rows.get("모집인원", ""))
        org = parse_org(rows.get("기관", ""))

        out.append({
            "idx": idx,
            "cat": cat,
            "g": g,
            "senior": senior,
            "age": age,
            "code": code,
            "rg": rg,
            "region": region_token,
            "dd_title": dd_title,
            "dd_text": txt(dd_el),
            "title": posting_title,
            "jcnt": jcnt,
            "count": count_display,
            "pay": pay,
            "rows": rows,
            "caution": caution,
            "caution_head": caution_head,
            "orig_href": orig_href,
            "orig_text": orig_text,
            "map_href": map_href,
            "deadline": dl,
            "org": org,
        })
    return cards, out


def assign_slugs(cards):
    used = set()
    for c in cards:
        ren = REGION_EN.get(c["region"]) or REGION_EN.get(c["g"]) or "job"
        code = c["code"]
        digits = re.sub(r"\D", "", code)
        if digits:
            tail = digits
        elif "상시" in code:
            tail = "sangsi"
        elif c["cat"] == "edu":
            tail = "edu"
        else:
            tail = "x"
        seed = f"{c['cat']}|{code}|{c['title']}|{c['orig_href']}"
        h = hashlib.sha1(seed.encode("utf-8")).hexdigest()
        length = 5
        slug = f"{ren}-{tail}-{h[:length]}"
        while slug in used:
            length += 1
            slug = f"{ren}-{tail}-{h[:length]}"
        used.add(slug)
        c["slug"] = slug + ".html"
    return cards


def landing_cards(slug: str, cards):
    if slug in ("bukgu", "gwangsan", "seogu", "namgu", "donggu"):
        name = {"bukgu": "북구", "gwangsan": "광산구", "seogu": "서구", "namgu": "남구", "donggu": "동구"}[slug]
        return [c for c in cards if c["g"] == name]
    if slug == "senior":
        return [c for c in cards if c["senior"] == "true"]
    if slug == "jeonnam":
        return [c for c in cards if c["cat"] == "near"]
    return []


# ---------------------------------------------------------------------------
# 카드 HTML (랜딩·상세 공용)
# ---------------------------------------------------------------------------
def card_html_with_link(orig_card, slug: str) -> str:
    """jobs/index.html 원본 카드에서 '상세 보기 →' 링크를 붙인 카드 HTML."""
    c = copy.deepcopy(orig_card)
    for old in c.xpath(f'.//a[{has_cls("dlink")}]'):
        old.getparent().remove(old)
    link_html = f'<a class="glink dlink" href="p/{esc(slug)}">상세 보기 →</a>'
    try:
        new_a = LH.fragment_fromstring(link_html)
    except Exception:
        new_a = None
    if new_a is not None:
        mp = c.xpath(f'.//a[{has_cls("maplink")}]')
        if mp:
            mp[0].addprevious(new_a)
        else:
            det = c.xpath(f'.//div[{has_cls("detail")}]')
            if det:
                det[0].append(new_a)
            else:
                c.append(new_a)
    return LH.tostring(c, encoding="unicode")


# ---------------------------------------------------------------------------
# 랜딩 nav / 렌더링
# ---------------------------------------------------------------------------
def nav_counts(cards):
    return {slug: len(landing_cards(slug, cards)) for slug in LANDING_ORDER}


def all_count_nav_html(counts, total, current=None, prefix="", jobs_href="./"):
    """랜딩·상세 공용: 맨 앞 '전체' 링크 포함 내비."""
    parts = []
    cur_attr = ' aria-current="page"' if current == "all" else ""
    parts.append(f'<a href="{jobs_href}"{cur_attr}>전체 <span class="cnt">{total}</span></a>')
    for slug in LANDING_ORDER:
        meta = LANDINGS[slug]
        attr = ' aria-current="page"' if current == slug else ""
        parts.append(
            f'<a href="{prefix}{slug}.html"{attr}>{esc(meta["nav"])} <span class="cnt">{counts[slug]}</span></a>'
        )
    return '<nav class="lpnav" aria-label="지역별·주제별 일자리 공고 페이지">' + "".join(parts) + "</nav>"


def head_block(doc_title, desc, canonical, css, lds, adsense: bool = True):
    ld_html = "\n".join(jsonld_script(x) for x in lds)
    ads_html = (ADSENSE + "\n") if adsense else ""
    return f"""<!doctype html>
<html lang="ko"><head>
{GA4}
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(doc_title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(doc_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:type" content="website">
<style>{css}{EXTRA_CSS}</style>
{ads_html}<link rel="canonical" href="{esc(canonical)}">
{ld_html}
</head><body>"""


def render_landing(slug: str, cards, orig_cards, css: str, date: str, counts: dict, total_cards: int) -> str:
    meta = LANDINGS[slug]
    sel = landing_cards(slug, cards)
    n = len(sel)
    canonical = f"{BASE}/jobs/{slug}.html"
    doc_title = meta["doc_title"].format(n=n)
    desc = meta["desc"].format(n=n)
    h1 = meta["h1"]

    # nav (전체 링크 포함, total 은 /jobs/ 카드 총수)
    nav_html = all_count_nav_html(counts, total_cards, current=slug, prefix="", jobs_href="./")

    cards_html = "\n    ".join(
        card_html_with_link(orig_cards[c["idx"]], c["slug"]) for c in sel
    )

    lds = [
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "광주 사장님 지원금 길잡이", "item": BASE + "/"},
                {"@type": "ListItem", "position": 2, "name": "광주·근교 일자리 공고", "item": BASE + "/jobs/"},
                {"@type": "ListItem", "position": 3, "name": meta["crumb"], "item": canonical},
            ],
        }
    ]
    if sel:
        lds.append({
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": f"{meta['name']} 일자리 공고",
            "numberOfItems": n,
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": c["title"], "url": f"{BASE}/jobs/p/{c['slug']}"}
                for i, c in enumerate(sel)
            ],
        })

    html_doc = head_block(doc_title, desc, canonical, css, lds)
    html_doc += f"""
<header><div class="wrap">
  <a class="back" href="./">← 일자리 공고 전체 보기</a> · <a class="back" href="../">광주 사장님 지원금 길잡이</a>
  <h1>{esc(h1)}</h1>
  <p class="basis">{date} 기준 {n}건 · 마감 빠른 순 · 기간제 채용·공공근로</p>
</div></header>
<main>
  <nav class="crumb" aria-label="현재 위치"><a href="../">홈</a> › <a href="./">일자리 공고</a> › <span>{esc(meta["crumb"])}</span></nav>
  <p class="lead">{esc(meta["lead"].format(n=n))}</p>
  {nav_html}
  <div class="joblist" id="jobList">
    {cards_html}
  </div>
  <p class="small note">{date} 기준으로 모은 공고 가운데 마감이 지나지 않은 것만 마감 빠른 순으로 정리했어요. 급여·모집인원에 '공고문 확인'이라고 적힌 곳은 확인된 내용이 없어 추정해서 적지 않았어요. 지원 전에 꼭 원문 공고를 보고 접수처·서류·자격을 확인하세요. 여기는 공식 기관이 아닙니다.</p>
  <p class="small note">일자리 공고를 더 찾아보려면 <a href="./">광주·근교 일자리 공고 전체 보기</a> · <a href="../guides/">사장님 길잡이 글</a></p>
</main>
<footer>여기는 공식 기관이 아니에요 신청 전에 꼭 원문을 확인해 주세요<br><a href="../">광주 사장님 지원금 길잡이</a> · <a href="./">일자리 공고 전체</a> · <a href="../guides/">사장님 길잡이 글</a> · <a href="../privacy.html">개인정보 처리방침</a> · <a href="https://jdstr86.github.io/contact.html">문의</a> · <a href="https://jdstr86.github.io/terms.html">이용약관</a></footer>
</body></html>
"""
    return html_doc


# ---------------------------------------------------------------------------
# 개별 공고 상세 페이지
# ---------------------------------------------------------------------------
def detail_urls(c):
    urls = []
    if c["g"] in DISTRICT_LANDING:
        urls.append((DISTRICT_LANDING[c["g"]], f"{c['g']} 일자리 공고"))
    if c["senior"] == "true":
        urls.append(("senior.html", "광주 어르신 일자리 공고"))
    if c["cat"] == "near":
        urls.append(("jeonnam.html", "전남 근교 일자리 공고"))
    # 중복 제거(순서 유지)
    seen, out = set(), []
    for u in urls:
        if u[0] not in seen:
            seen.add(u[0])
            out.append(u)
    return out


def render_detail(c, css: str, date: str, counts: dict, total_cards: int) -> str:
    slug = c["slug"]
    canonical = f"{BASE}/jobs/p/{slug}"
    region = c["region"] or c["g"]
    dl = c["deadline"]
    dl_suffix = dl["short"] if dl["short"] == "모집중" else f"마감 {dl['short']}"
    doc_title = f"[{region}] {c['title']} ({dl_suffix}) | 광주 일자리"
    pay_desc = "급여는 공고문 확인" if "공고문 확인" in c["pay"] or not c["pay"] else (
        "국비 무료 교육" if c["pay"] == "국비 무료 교육" else f"급여 {c['pay']}"
    )
    desc = f"{region} {c['title']} — {pay_desc}, 모집 {c['count']}, 마감 {dl['desc']}. 자격조건·근무조건·접수방법·필요서류를 정리했어요."
    if len(desc) > 158:
        desc = desc[:155].rstrip() + "…"

    # facts rows (원문 확인 값 그대로)
    order = ["마감", "급여·근무조건", "모집인원", "자격조건", "접수방법", "필요서류·지참물", "기관", "국민연금 가입 사업장"]
    rows = c["rows"]
    drow_html = []
    if c["age"]:
        drow_html.append(f'<div class="drow"><span class="dk">지원 나이</span><span class="dv">{esc(c["age"])}</span></div>')
    for k in order:
        if rows.get(k):
            drow_html.append(f'<div class="drow"><span class="dk">{esc(k)}</span><span class="dv">{esc(rows[k])}</span></div>')
    for k, v in rows.items():
        if k not in order:
            drow_html.append(f'<div class="drow"><span class="dk">{esc(k)}</span><span class="dv">{esc(v)}</span></div>')

    caution_html = ""
    if c["caution"]:
        caution_html = f'<div class="caution"><b>{esc(c["caution_head"] or "꼭 확인하세요")}</b><p>{esc(c["caution"])}</p></div>'

    map_html = ""
    if c["map_href"]:
        map_html = f'<a class="glink maplink" href="{esc(c["map_href"])}" target="_blank" rel="noopener">📍 위치·길찾기</a>'
    orig_html = ""
    if c["orig_href"]:
        orig_html = f'<a class="orig" href="{esc(c["orig_href"])}" target="_blank" rel="noopener">{esc(c["orig_text"] or "원문 공고 보기 →")}</a>'

    # Breadcrumb
    crumbs = [
        (BASE + "/", "광주 사장님 지원금 길잡이"),
        (BASE + "/jobs/", "광주·근교 일자리 공고"),
    ]
    rel_links = detail_urls(c)
    for fn, label in rel_links:
        crumbs.append((f"{BASE}/jobs/{fn}", label))
    short_name = c["title"] if len(c["title"]) <= 34 else c["title"][:33].rstrip() + "…"
    crumbs.append((canonical, short_name))
    lds = [
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": nm, "item": url}
                for i, (url, nm) in enumerate(crumbs)
            ],
        }
    ]

    # JobPosting — 확인된 값만 넣는다 (미확인 필드는 생략)
    if c["cat"] != "edu":
        jp = {
            "@context": "https://schema.org",
            "@type": "JobPosting",
            "title": c["title"],
            "description": build_description(c),
            "url": canonical,
        }
        if dl["iso"]:
            jp["validThrough"] = dl["iso"]
        jp["hiringOrganization"] = {"@type": "Organization", "name": c["org"]}
        jp["jobLocation"] = job_location(c["cat"], region)
        emp = parse_employment_type(c["title"], rows.get("급여·근무조건", ""))
        if emp:
            jp["employmentType"] = emp
        sal = parse_salary(c["pay"])
        if sal:
            jp["baseSalary"] = sal
        lds.append(jp)

    # visible breadcrumb
    crumb_parts = []
    for i, (url, nm) in enumerate(crumbs[:-1]):
        # 절대 URL → 상대 경로로
        if url == BASE + "/":
            href = "../../"
        elif url == BASE + "/jobs/":
            href = "../"
        elif url.startswith(BASE + "/jobs/"):
            href = "../" + url[len(BASE + "/jobs/"):]
        else:
            href = url
        crumb_parts.append(f'<a href="{esc(href)}">{esc(nm)}</a>')
    crumb_html = " › ".join(crumb_parts) + f' › <span>{esc(short_name)}</span>'

    backlinks = "".join(
        f'<a href="../{esc(fn)}">{esc(label)} 보기 →</a>' for fn, label in rel_links
    )
    backlinks += '<a href="../">일자리 공고 전체 보기 →</a>'

    # 같은 조건 nav (랜딩 7개 + 전체) — 상세 페이지 기준 상대경로 ../
    nav_pre = all_count_nav_html(counts, total_cards, current=None, prefix="../", jobs_href="../")

    html_doc = head_block(doc_title, desc, canonical, css, lds, adsense=ADSENSE_ON_DETAIL)
    html_doc += f"""
<header><div class="wrap">
  <a class="back" href="../">← 일자리 공고 전체 보기</a> · <a class="back" href="../../">광주 사장님 지원금 길잡이</a>
  <h1>{esc(c["title"])}</h1>
  <p class="basis">{esc(region)} · 검색코드 {esc(c["code"])} · 모집 {esc(c["count"])} · {esc(dl["desc"])}</p>
</div></header>
<main>
  <nav class="crumb" aria-label="현재 위치">{crumb_html}</nav>
  <section class="dpanel" aria-label="공고 핵심 내용">
    <div class="dgrid">
      {"".join(drow_html)}
    </div>
    {caution_html}
    {map_html}
    {orig_html}
  </section>
  <section class="dpanel" aria-label="같은 조건 공고 더 보기">
    <h2>같은 조건 공고 더 보기</h2>
    <div class="backlinks">{backlinks}</div>
  </section>
  <section class="dpanel" aria-label="다른 지역·주제 일자리 공고">
    <h2>다른 지역·주제 일자리 공고</h2>
    {nav_pre}
  </section>
  <p class="smallnote">{esc(date)} 기준으로 정리한 공고예요. 이 페이지는 공식 기관 페이지가 아니라 원문 공고의 핵심 내용을 옮겨 적은 것이에요. 급여·자격·마감은 원문 공고문을 꼭 확인하세요. '공고문 확인'으로 적힌 항목은 확인된 내용이 없어 추정하지 않은 것이에요.</p>
</main>
<footer>여기는 공식 기관이 아니에요 신청 전에 꼭 원문을 확인해 주세요<br><a href="../../">광주 사장님 지원금 길잡이</a> · <a href="../">일자리 공고 전체</a> · <a href="../../guides/">사장님 길잡이 글</a> · <a href="../../privacy.html">개인정보 처리방침</a> · <a href="https://jdstr86.github.io/contact.html">문의</a> · <a href="https://jdstr86.github.io/terms.html">이용약관</a></footer>
</body></html>
"""
    return html_doc


def build_description(c) -> str:
    rows = c["rows"]
    lines = []
    if c["age"]:
        lines.append(f"지원 나이: {c['age']}")
    for k in ["마감", "급여·근무조건", "모집인원", "자격조건", "접수방법", "필요서류·지참물", "기관"]:
        if rows.get(k):
            lines.append(f"{k}: {rows[k]}")
    if c["caution"]:
        lines.append(f"꼭 확인하세요: {c['caution']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# jobs/index.html 패치
# ---------------------------------------------------------------------------
NAV_START = "<!-- SEO_LANDING_NAV_START -->"
NAV_END = "<!-- SEO_LANDING_NAV_END -->"
CSS_START = "/* SEO_PAGES_CSS_START */"
CSS_END = "/* SEO_PAGES_CSS_END */"


def patch_jobs_index(raw: str, cards, counts, date: str):
    n = len(cards)
    # 1) title / description / og
    title = "2027 광주 일자리·기간제 채용·공공근로 공고 (5개 구·어르신·전남) | 광주 사장님 지원금 길잡이"
    desc = (
        f"2027년 광주 북구·광산구·서구·남구·동구와 전남 근교 기간제 채용·공공근로·어르신(시니어) "
        f"일자리 공고를 마감 빠른 순으로 정리했어요. {date} 기준 {n}건, 급여·자격조건·접수방법과 원문 링크를 함께 확인하세요."
    )
    og_title = "2027 광주 일자리·기간제 채용·공공근로 공고 (5개 구·어르신·전남)"
    og_desc = f"광주 5개 구와 전남 근교 기간제 채용·공공근로·어르신(시니어) 일자리 공고 {n}건을 마감 빠른 순으로 ({date} 기준)"
    raw = re.sub(r"<title>.*?</title>", lambda m: f"<title>{esc(title)}</title>", raw, count=1)
    raw = re.sub(
        r'<meta name="description" content="[^"]*">',
        lambda m: f'<meta name="description" content="{esc(desc)}">',
        raw, count=1,
    )
    raw = re.sub(
        r'<meta property="og:title" content="[^"]*">',
        lambda m: f'<meta property="og:title" content="{esc(og_title)}">',
        raw, count=1,
    )
    raw = re.sub(
        r'<meta property="og:description" content="[^"]*">',
        lambda m: f'<meta property="og:description" content="{esc(og_desc)}">',
        raw, count=1,
    )
    # og:url (없으면 canonical 앞에 추가)
    if 'property="og:url"' not in raw:
        raw = raw.replace(
            '<link rel="canonical"',
            f'<meta property="og:url" content="{BASE}/jobs/">\n<link rel="canonical"',
            1,
        )
    # 2) h1 + basis
    raw = re.sub(
        r"<h1>.*?</h1>",
        lambda m: f"<h1>2027 광주 일자리·기간제 채용·공공근로 공고</h1>",
        raw, count=1, flags=re.S,
    )
    raw = re.sub(
        r'<p class="basis">.*?</p>',
        lambda m: f'<p class="basis">광주 5개 구 · 어르신 · 전남 근교 · {date} 기준 {n}건 · 마감 빠른 순</p>',
        raw, count=1, flags=re.S,
    )
    # 3) CSS 추가
    if CSS_START in raw and CSS_END in raw:
        raw = re.sub(
            re.escape(CSS_START) + r".*?" + re.escape(CSS_END),
            lambda m: EXTRA_CSS.strip(),
            raw, count=1, flags=re.S,
        )
    else:
        raw = raw.replace("</style>", EXTRA_CSS.strip() + "\n</style>", 1)
    # 4) 랜딩 내비 + 소개 문구
    nav_links = []
    for slug in LANDING_ORDER:
        m = LANDINGS[slug]
        nav_links.append(f'<a href="{slug}.html">{esc(m["nav"])} <span class="cnt">{counts[slug]}</span></a>')
    nav_html = f'<nav class="lpnav" aria-label="지역별·주제별 일자리 공고 페이지">' + "".join(nav_links) + "</nav>"
    block = (
        f"{NAV_START}\n"
        f'  <p class="lead">2027년 광주 북구·광산구·서구·남구·동구와 전남 근교의 <b>기간제 채용·공공근로·어르신(시니어) 일자리</b> '
        f"공고를 마감 빠른 순으로 정리했어요. 구별·어르신·전남 근교 전용 페이지에서 해당 조건의 공고만 따로 모아 볼 수 있어요.</p>\n"
        f"  {nav_html}\n"
        f"  {NAV_END}"
    )
    if NAV_START in raw and NAV_END in raw:
        raw = re.sub(
            re.escape(NAV_START) + r".*?" + re.escape(NAV_END),
            lambda m: block,
            raw, count=1, flags=re.S,
        )
    else:
        anchor = '<section id="jobs" aria-label="광주·근교 일자리 공고 목록">'
        if anchor in raw:
            raw = raw.replace(anchor, anchor + "\n  " + block, 1)
        else:
            raw = raw.replace("<main>", "<main>\n  " + block, 1)

    # 5) 카드마다 '상세 보기 →' 링크 (텍스트 레벨, 뒤에서부터)
    starts = [m.start() for m in re.finditer(r'<details class="job\b', raw)]
    if len(starts) != len(cards):
        raise RuntimeError(f"카드 수 불일치: raw={len(starts)} parsed={len(cards)}")
    for i in range(len(starts) - 1, -1, -1):
        st = starts[i]
        end = raw.find("</details>", st)
        if end == -1:
            raise RuntimeError(f"카드 {i} 닫는 태그를 찾지 못함")
        seg = raw[st:end]
        new_a = f'<a class="glink dlink" href="p/{esc(cards[i]["slug"])}">상세 보기 →</a>'
        if 'class="glink dlink"' in seg:
            seg_new = re.sub(r'<a class="glink dlink"[^>]*>.*?</a>', lambda m: new_a, seg, count=1)
        else:
            idx = seg.find('<a class="glink maplink"')
            if idx == -1:
                idx = seg.rfind("</div>")
                if idx == -1:
                    raise RuntimeError(f"카드 {i} detail 끝을 찾지 못함")
            seg_new = seg[:idx] + new_a + "\n        " + seg[idx:]
        raw = raw[:st] + seg_new + raw[end:]
    return raw


# ---------------------------------------------------------------------------
# sitemap.xml
# ---------------------------------------------------------------------------
def patch_sitemap(raw: str, landing_urls, detail_urls_list, date: str, n_cards: int) -> str:
    entries = []
    for m in re.finditer(r"<url><loc>(.*?)</loc><lastmod>(.*?)</lastmod></url>", raw):
        loc, lm = m.group(1), m.group(2)
        if loc.endswith("/privacy.html"):
            continue  # noindex 페이지 제외
        if re.search(r"/jobs/(p/)?[^/]+\.html$", loc):
            continue  # 예전에 생성된 랜딩·상세는 다시 붙인다
        entries.append([loc, lm])
    # /jobs/ 바로 뒤에 landing + detail 을 넣는다
    out = []
    inserted = False
    for loc, lm in entries:
        if loc in (BASE + "/",):
            lm = date
        if loc in (BASE + "/jobs/",):
            lm = date
            out.append((loc, lm))
            for u in landing_urls:
                out.append((u, date))
            for u in detail_urls_list:
                out.append((u, date))
            inserted = True
        else:
            out.append((loc, lm))
    if not inserted:
        out.append((BASE + "/jobs/", date))
        for u in landing_urls:
            out.append((u, date))
        for u in detail_urls_list:
            out.append((u, date))
    # 중복 제거(첫 등장 유지)
    seen = set()
    final = []
    for loc, lm in out:
        if loc in seen:
            continue
        seen.add(loc)
        final.append((loc, lm))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lm in final:
        lines.append(f"  <url><loc>{loc}</loc><lastmod>{lm}</lastmod></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="gwangju-grant-guide /jobs/ SEO 페이지 빌더")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--lastmod", default=None, help="sitemap lastmod·기준일 (기본: 오늘 KST)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    jobs_dir = root / "jobs"
    p_dir = jobs_dir / "p"
    idx = jobs_dir / "index.html"
    sitemap = root / "sitemap.xml"
    date = args.lastmod or datetime.datetime.now(KST).strftime("%Y-%m-%d")

    raw = idx.read_text(encoding="utf-8")
    style_m = re.search(r"<style>(.*?)</style>", raw, re.S)
    if not style_m:
        raise SystemExit("jobs/index.html 에서 <style> 을 찾지 못했습니다")
    css = style_m.group(1).strip()

    orig_cards, cards = parse_cards(raw)
    assign_slugs(cards)
    counts = nav_counts(cards)
    total_cards = len(cards)

    # slug 충돌/이상 검사
    slugs = [c["slug"] for c in cards]
    assert len(set(slugs)) == len(slugs), "slug 충돌"
    for s in slugs:
        assert re.fullmatch(r"[a-z0-9][a-z0-9-]*\.html", s), f"안전하지 않은 slug: {s}"

    # 1) jobs/index.html 패치
    new_index = patch_jobs_index(raw, cards, counts, date)

    # 2) 랜딩 7개
    landing_files = {}
    for slug in LANDING_ORDER:
        landing_files[slug] = render_landing(slug, cards, orig_cards, css, date, counts, total_cards)

    # 3) 개별 상세
    detail_files = {c["slug"]: render_detail(c, css, date, counts, total_cards) for c in cards}

    # 4) sitemap
    landing_urls = [f"{BASE}/jobs/{slug}.html" for slug in LANDING_ORDER]
    detail_urls_list = [f"{BASE}/jobs/p/{c['slug']}" for c in cards]
    old_sm = sitemap.read_text(encoding="utf-8")
    new_sm = patch_sitemap(old_sm, landing_urls, detail_urls_list, date, total_cards)

    # 검증: JSON-LD 파싱 + lxml 파싱
    def check_html(name, doc):
        LH.fromstring(doc)
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', doc, re.S):
            json.loads(m.group(1).replace("<\\/", "</"))
        for bad in ("& ", " & "):
            pass
    check_html("jobs/index.html", new_index)
    for slug, doc in landing_files.items():
        check_html(f"jobs/{slug}.html", doc)
    for slug, doc in detail_files.items():
        check_html(f"jobs/p/{slug}", doc)

    summary = {
        "date": date,
        "cards": total_cards,
        "landing_counts": counts,
        "detail_pages": len(detail_files),
        "sitemap_urls": new_sm.count("<loc>"),
        "jobposting": sum(
            1 for c in cards if c["cat"] != "edu"
        ),
        "with_baseSalary": sum(1 for c in cards if parse_salary(c["pay"])),
        "with_validThrough": sum(1 for c in cards if c["deadline"]["iso"]),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if args.dry_run:
        print("[dry-run] 파일은 쓰지 않았습니다.")
        return

    idx.write_text(new_index, encoding="utf-8")
    for slug, doc in landing_files.items():
        (jobs_dir / f"{slug}.html").write_text(doc, encoding="utf-8")
    p_dir.mkdir(exist_ok=True)
    for fn in p_dir.glob("*.html"):
        if fn.name not in detail_files:
            fn.unlink()
    for fn, doc in detail_files.items():
        (p_dir / fn).write_text(doc, encoding="utf-8")
    sitemap.write_text(new_sm, encoding="utf-8")
    print(f"작성 완료: jobs/index.html, 랜딩 {len(landing_files)}개, 상세 {len(detail_files)}개, sitemap {new_sm.count('<loc>')} URL")


if __name__ == "__main__":
    main()
