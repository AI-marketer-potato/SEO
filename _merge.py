#!/usr/bin/env python3
"""검색으로 찾은 홈페이지를 CSV에 병합하고 이메일 추출."""

import csv
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse

import requests

CSV_PATH = "/Users/daniel_0220/Desktop/about_coding/jobkoreawantedsaramin/searchword_new.csv"
RESULTS_PATH = "/Users/daniel_0220/Desktop/about_coding/jobkoreawantedsaramin/_results.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept-Language": "ko,en;q=0.9",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CAREER_HINTS = ["recruit", "career", "hire", "hr", "people", "job", "talent", "apply"]
EMAIL_BLACKLIST = [".png", ".jpg", ".gif", ".svg", ".webp", "noreply", "no-reply",
                    "donotreply", "sentry.io", "example.", "wixpress", "wordpress.com",
                    "u003e", "u002e", "sentry."]


def normalize_company(name):
    """회사명 정규화 - 매핑 키와 비교용."""
    n = name
    # 양쪽 ㈜, (주), 주식회사, 유한회사 제거
    n = re.sub(r"[㈜]", "", n)
    n = re.sub(r"\(주\)|주식회사|유한회사|농업회사법인|주\)", "", n)
    n = re.sub(r"\([^)]*\)", "", n).strip()
    return n.strip()


def fetch(url, timeout=10):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass
    return None


def extract_emails(html, domain=None):
    if not html:
        return None, None
    emails = set()
    for e in EMAIL_RE.findall(html):
        el = e.lower()
        if any(b in el for b in EMAIL_BLACKLIST):
            continue
        if not re.match(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$", e):
            continue
        emails.add(e)
    if not emails:
        return None, None
    pool = list(emails)
    if domain:
        d = domain.lower()
        matching = [e for e in pool if d in e.lower()]
        if matching:
            pool = matching
    career = next((e for e in pool if any(k in e.lower() for k in CAREER_HINTS)), None)
    general = career or pool[0]
    return general, career


def find_email_on_site(homepage):
    """홈페이지 + 일반 contact/recruit 경로에서 이메일 추출."""
    if not homepage:
        return None, None
    parsed = urlparse(homepage)
    domain = parsed.netloc.lower().lstrip("www.")
    base = f"{parsed.scheme}://{parsed.netloc}"
    main = fetch(homepage)
    eg, ec = extract_emails(main or "", domain)
    if ec:
        return eg, ec
    for path in ["/contact", "/recruit", "/recruitment", "/careers", "/career",
                  "/about", "/contact-us", "/footer", "/jobs",
                  "/info", "/회사소개", "/inquiry"]:
        page = fetch(base + path)
        if not page:
            continue
        eg2, ec2 = extract_emails(page, domain)
        if ec2:
            return eg2 or eg, ec2
        if eg2 and not eg:
            eg = eg2
    return eg, ec


def main():
    with open(RESULTS_PATH, encoding="utf-8") as f:
        results = json.load(f)

    # 정규화 키로 매핑
    norm_results = {normalize_company(k).lower(): (k, v) for k, v in results.items()}

    with open(CSV_PATH, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fn = reader.fieldnames

    # 1) 홈페이지 매핑
    matched_hp = 0
    for r in rows:
        key = normalize_company(r["company"]).lower()
        if key in norm_results:
            r["homepage"] = norm_results[key][1]
            matched_hp += 1

    print(f"Homepage matched: {matched_hp}/{len(rows)}")

    # 2) 이메일 추출 (홈페이지가 있는 row만)
    def enrich(r):
        if r["homepage"] and not r["email"]:
            eg, ec = find_email_on_site(r["homepage"])
            if ec:
                r["email"] = ec
                r["career_email"] = ec
            elif eg:
                r["email"] = eg
        return r

    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {ex.submit(enrich, r): r for r in rows}
        out = []
        for fut in as_completed(futures):
            try:
                out.append(fut.result())
            except Exception:
                out.append(futures[fut])

    order = {r["posting_url"]: i for i, r in enumerate(rows)}
    out.sort(key=lambda r: order[r["posting_url"]])

    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fn)
        w.writeheader()
        w.writerows(out)

    hp = sum(1 for r in out if r["homepage"])
    em = sum(1 for r in out if r["email"])
    print(f"Final - hp: {hp}/{len(out)} | em: {em}/{len(out)}")


if __name__ == "__main__":
    main()
