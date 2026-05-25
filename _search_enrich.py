#!/usr/bin/env python3
"""회사명을 검색엔진(DuckDuckGo)에서 직접 검색해 홈페이지/이메일 추출."""

import csv
import os
import re
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, quote_plus

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger(__name__)

BASE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE, "searchword.csv")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept-Language": "ko,en;q=0.9",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

EXCLUDE_DOMAINS = {
    "wanted.co.kr", "wantedlab.com", "jobkorea.co.kr", "alog.jobkorea.co.kr",
    "alog2.jobkorea.co.kr", "saramin.co.kr", "saraminhr.co.kr", "scout.co.kr",
    "google.com", "googletagmanager.com", "googleapis.com",
    "facebook.com", "instagram.com", "youtube.com", "blog.naver.com",
    "naver.com", "kakao.com", "kakaocorp.com", "daum.net",
    "linkedin.com", "github.com", "twitter.com", "x.com",
    "amazon.com", "amazonaws.com", "tiktok.com", "apple.com", "microsoft.com",
    "doubleclick.net", "cloudflare.com", "duckduckgo.com", "wikipedia.org",
    "namu.wiki", "blog.com", "tistory.com", "incruit.com", "albamon.com",
    "rocketpunch.com", "thevc.kr", "innoforest.co.kr", "jumpit.co.kr",
    "programmers.co.kr", "wadiz.kr", "disquiet.io", "linktr.ee",
}

CAREER_HINTS = ["recruit", "career", "hire", "hr", "people", "job", "talent"]


def ddg_search(query, num=8):
    """DuckDuckGo HTML 검색."""
    try:
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers=HEADERS,
            timeout=12,
        )
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "html.parser")
        results = []
        for a in soup.select("a.result__a"):
            href = a.get("href", "")
            # DDG wraps URLs in their redirect; parse out
            from urllib.parse import parse_qs, urlparse as up
            qs = parse_qs(up(href).query)
            url = qs.get("uddg", [href])[0]
            results.append(url)
            if len(results) >= num:
                break
        return results
    except Exception as e:
        log.debug("ddg fail: %s", e)
        return []


def is_excluded(url):
    try:
        d = urlparse(url).netloc.lower().lstrip("www.")
        return any(ex in d for ex in EXCLUDE_DOMAINS)
    except Exception:
        return True


def root_url(url):
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def fetch(url, timeout=10):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass
    return None


def extract_emails(html, company_domain=None):
    if not html:
        return None, None
    emails = set()
    for e in EMAIL_RE.findall(html):
        el = e.lower()
        if any(b in el for b in [".png", ".jpg", ".gif", ".svg", ".webp", "noreply",
                                   "no-reply", "donotreply", "sentry.io", "example.",
                                   "wixpress", "wordpress.com"]):
            continue
        emails.add(e)
    if not emails:
        return None, None
    # 회사 도메인 매칭 우선
    matching = []
    if company_domain:
        cd = company_domain.lower()
        for e in emails:
            if cd in e.lower():
                matching.append(e)
    pool = matching if matching else list(emails)
    career = next((e for e in pool if any(k in e.lower() for k in CAREER_HINTS)), None)
    general = career or pool[0]
    return general, career


def find_homepage(company):
    """회사명으로 검색해서 홈페이지 추출."""
    # 회사명 정리: ㈜, (주), 주식회사 제거
    clean = re.sub(r"^[㈜\(\)주식회사 ]+", "", company)
    clean = re.sub(r"\(.*?\)", "", clean).strip()
    queries = [f"{clean} 공식 홈페이지", f"{clean} 회사 홈페이지", clean]
    for q in queries:
        urls = ddg_search(q, num=5)
        for url in urls:
            if is_excluded(url):
                continue
            # 너무 깊은 경로(블로그글 등) 회피 - root 도메인 또는 짧은 path
            p = urlparse(url)
            if len(p.path) > 50:
                continue
            return root_url(url), url
    return None, None


def find_email(homepage_root):
    """홈페이지에서 이메일 찾기 - 메인 + contact/recruit 페이지."""
    domain = urlparse(homepage_root).netloc.lower().lstrip("www.")
    main = fetch(homepage_root)
    eg, ec = extract_emails(main or "", domain)
    if ec:
        return eg, ec
    for path in ["/contact", "/recruit", "/careers", "/career", "/about",
                  "/recruitment", "/jobs", "/contact-us", "/회사소개"]:
        page = fetch(homepage_root + path)
        if not page:
            continue
        eg2, ec2 = extract_emails(page, domain)
        if ec2:
            return eg2, ec2
        if eg2 and not eg:
            eg = eg2
    return eg, ec


def enrich(row):
    if row.get("homepage") and row.get("email"):
        return row
    company = row["company"]
    hp_root, hp_url = find_homepage(company)
    if hp_root:
        row["homepage"] = hp_url or hp_root
        if not row.get("email"):
            eg, ec = find_email(hp_root)
            if ec:
                row["email"] = ec
                row["career_email"] = ec
            elif eg:
                row["email"] = eg
    log.info("[%s] %s -> hp=%s | em=%s",
             row["site"], company[:25], (row["homepage"] or "")[:50], row["email"] or "")
    return row


def main():
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fieldnames = reader.fieldnames

    log.info("Total rows to enrich: %d", len(rows))

    enriched = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(enrich, r): r for r in rows}
        for fut in as_completed(futures):
            try:
                enriched.append(fut.result())
            except Exception as e:
                log.error("err: %s", e)
                enriched.append(futures[fut])

    order = {r["posting_url"]: i for i, r in enumerate(rows)}
    enriched.sort(key=lambda r: order[r["posting_url"]])

    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(enriched)

    hp = sum(1 for r in enriched if r["homepage"])
    em = sum(1 for r in enriched if r["email"])
    log.info("Done. hp: %d/%d | em: %d/%d", hp, len(enriched), em, len(enriched))


if __name__ == "__main__":
    main()
