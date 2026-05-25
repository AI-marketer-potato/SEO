#!/usr/bin/env python3
"""searchword.csv의 각 homepage를 확인해 '자체 블로그/콘텐츠 운영' 유무를 판별.

사이트 자체가 블로그 기능을 하는 경우도 '운영 중(own)'으로 본다.
콘텐츠 운영이 전혀 없는 회사만 noblog.csv로 추린다.

blog_status:
  own          - 자체 블로그/콘텐츠 운영 신호 발견 -> 제외
  naver_only   - 네이버 블로그 링크만 존재 -> 포함
  none         - 콘텐츠 신호 없음 -> 포함
  recruit_page - homepage가 채용/외부 플랫폼이라 판별 불가 -> 포함(검토)
  no_homepage  - homepage 비어있음 -> 포함
  unreachable  - 접속 실패 -> 포함(검토)
"""

import csv
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse

import requests

SRC = "searchword.csv"
OUT = "noblog.csv"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept-Language": "ko,en;q=0.9",
}

NAVER_HOSTS = ("blog.naver.com", "post.naver.com", "m.blog.naver.com", "blog.me")
EXTERNAL_BLOG_HOSTS = (
    "tistory.com", "brunch.co.kr", "medium.com", "velog.io",
    "egloos.com", "wordpress.com", "blogspot.com", "wixsite.com",
)
RECRUIT_HOSTS = (
    "greetinghr.com", "recruitin.co.kr", "career", "recruit", "jobs.",
    "wanted.co.kr", "saramin", "catch.co.kr", "jobkorea", "notion.site",
    "oopy.io", "rallit.com", "team.career",
)
KR_SLD = ("co.kr", "or.kr", "go.kr", "ne.kr", "pe.kr", "re.kr", "ac.kr", "com.kr")

# 자사 도메인 내 콘텐츠/블로그 경로
CONTENT_PATH_RE = re.compile(
    r"(^|/)(blog|insight|insights|news|newsroom|magazine|story|stories|media|"
    r"press|column|columns|post|posts|article|articles|trend|trends|content|"
    r"contents|journal|notes?|review|reviews|tips?|guide|guides)(/|$|\.)"
)
# 페이지 자체의 콘텐츠 운영 신호
RSS_RE = re.compile(r'type=["\']application/(?:rss|atom)\+xml', re.I)
FEED_HREF_RE = re.compile(r'href=["\'][^"\']*/(?:feed|rss|atom)(?:/|\.xml|["\'])', re.I)
CMS_RE = re.compile(r"wp-content|wp-json|/ghost/|powered by ghost|tistory|ghost-sdk", re.I)
OG_ARTICLE_RE = re.compile(
    r'property=["\']og:type["\'][^>]*content=["\']article', re.I
)
KR_NAV_RE = re.compile(r"블로그|매거진|인사이트|스토리|뉴스룸|칼럼|아티클|콘텐츠|보도자료")
DATE_RE = re.compile(r"20\d{2}\s?[.\-/년]\s?\d{1,2}\s?[.\-/월]\s?\d{1,2}")


def reg_domain(host: str) -> str:
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in KR_SLD:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def fetch(url: str, timeout: int = 10):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass
    return None


def check_blog(homepage: str) -> str:
    if not homepage or not homepage.strip():
        return "no_homepage"
    hp = homepage.lower()
    if any(h in hp for h in RECRUIT_HOSTS):
        return "recruit_page"

    html = fetch(homepage)
    if html is None:
        return "unreachable"

    base_dom = reg_domain(urlparse(homepage).netloc)
    hrefs = re.findall(r'href=["\']([^"\']+)["\']', html, re.I)

    own_blog = False
    naver_blog = False
    for h in hrefs:
        p = urlparse(urljoin(homepage, h))
        host = p.netloc.lower()
        path = p.path.lower()
        if any(n in host for n in NAVER_HOSTS):
            naver_blog = True
            continue
        if any(x in host for x in EXTERNAL_BLOG_HOSTS):
            continue
        if host.startswith("blog.") and reg_domain(host) == base_dom:
            own_blog = True
        elif CONTENT_PATH_RE.search(path) and reg_domain(host) == base_dom:
            own_blog = True

    # 사이트 자체가 콘텐츠/블로그 기능을 하는 경우
    if not own_blog:
        if (RSS_RE.search(html) or FEED_HREF_RE.search(html) or CMS_RE.search(html)
                or OG_ARTICLE_RE.search(html) or KR_NAV_RE.search(html)
                or len(DATE_RE.findall(html)) >= 5):
            own_blog = True

    if own_blog:
        return "own"
    return "naver_only" if naver_blog else "none"


def main():
    with open(SRC, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fn = list(reader.fieldnames)

    def work(r):
        r["blog_status"] = check_blog(r["homepage"])
        return r

    with ThreadPoolExecutor(max_workers=12) as ex:
        futures = {ex.submit(work, r): i for i, r in enumerate(rows)}
        for fut in as_completed(futures):
            try:
                fut.result()
            except Exception:
                rows[futures[fut]]["blog_status"] = "unreachable"

    noblog = [r for r in rows if r["blog_status"] != "own"]
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fn + ["blog_status"])
        w.writeheader()
        w.writerows(noblog)

    c = Counter(r["blog_status"] for r in rows)
    print(f"전체 {len(rows)}건 분류: {dict(c)}")
    print(f"noblog.csv 저장: {len(noblog)}건 (own {c.get('own', 0)}건 제외)")


if __name__ == "__main__":
    main()
