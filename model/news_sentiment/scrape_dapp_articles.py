"""Find and scrape news articles about each DApp, and keep the sentences that mention it.

Discovery (where candidate article URLs come from):
  corpus   URLs already matched to a DApp in data/dapp_mentions.csv (Cointelegraph,
           The Block, Ethereum Foundation blog, ...). Their stored headlines are often
           rebuilt from URL slugs; scraping recovers the real headline and the body text.
  gdelt    GDELT DOC 2.0 API (api.gdeltproject.org), a global news index from 2017 on.
           One query per DApp: its name(s) AND a crypto context term, English only,
           from 6 months before launch to 9 months after. Max 1 request / 5 s.
  gnews    Google News RSS search, for current headlines (headline + outlet + date only;
           its links are redirects, so bodies are not fetched).

Fetching (fetch step):
  - robots.txt is checked for every domain and respected; disallowed URLs are skipped
  - at most one request per domain every DOMAIN_DELAY seconds, domains in parallel
  - pages over 3 MB, non-HTML and bot-checkpoint responses (403/429/503) are skipped,
    never retried with tricks
  - each result (text or failure status) is cached in data/article_text/ (not in Git), so
    the scraper is resumable and never fetches a URL twice
  - text and metadata (title, publish date) are extracted with trafilatura

Output: data/dapp_articles.csv, one row per (DApp, article):
  slug, alias, url, domain, source_kind, published, month, title, title_is_real,
  n_alias_hits, text_chars, dapp_text (headline + up to 5 sentences naming the DApp),
  fetch_status

  python model/news_sentiment/scrape_dapp_articles.py --discover corpus gdelt
  python model/news_sentiment/scrape_dapp_articles.py --fetch --max-fetch 5000
  python model/news_sentiment/scrape_dapp_articles.py --build
  python model/news_sentiment/scrape_dapp_articles.py --all       # all three steps
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import threading
import time
import urllib.robotparser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlparse

import numpy as np
import pandas as pd
import requests

from build_features import dapp_aliases
from common import DATA, LIFECYCLE_CSV, USER_AGENT

TEXT_DIR = DATA / "article_text"
GDELT_DIR = DATA / "gdelt"
CANDIDATES_CSV = DATA / "article_candidates.csv"
OUT_CSV = DATA / "dapp_articles.csv"
for d in (TEXT_DIR, GDELT_DIR):
    d.mkdir(parents=True, exist_ok=True)

GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_DELAY = 6.0
GDELT_START = pd.Timestamp("2017-01-01")
CONTEXT = "(crypto OR ethereum OR defi OR blockchain OR token OR nft)"
DOMAIN_DELAY = 3.0
MAX_BYTES = 3_000_000
TIMEOUT = 25
WORKERS = 8
PRE_MONTHS, POST_MONTHS = 6, 9
SKIP_DOMAINS = {"news.google.com", "twitter.com", "x.com", "t.me", "reddit.com", "youtube.com"}

_sess = threading.local()


def http() -> requests.Session:
    if not hasattr(_sess, "s"):
        _sess.s = requests.Session()
        _sess.s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en"})
    return _sess.s


def _hash(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()


def domain_of(url: str) -> str:
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


def load_targets() -> pd.DataFrame:
    life = pd.read_csv(LIFECYCLE_CSV)
    life = life[life["launch_month"].notna()].copy()
    life["launch_month"] = pd.to_datetime(life["launch_month"])
    life["aliases"] = [sorted(dapp_aliases(r.slug, r.name, r.parent_protocol), key=len)
                       for r in life.itertuples(index=False)]
    return life[life["aliases"].map(len) > 0]


def alias_regex(aliases) -> re.Pattern:
    parts = [r"\b" + r"[\s\-]+".join(map(re.escape, a.split())) + r"\b" for a in aliases]
    return re.compile("|".join(parts), re.I)


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #
def discover_corpus() -> pd.DataFrame:
    m = pd.read_csv(DATA / "dapp_mentions.csv")
    m = m.rename(columns={"source": "outlet"})
    m["source_kind"] = "corpus"
    m["seen"] = pd.to_datetime(m["month"].astype(str) + "-01", errors="coerce")
    return m[["slug", "alias", "url", "source_kind", "outlet", "title", "seen"]]


def _gdelt_query(aliases) -> str:
    terms = [f'"{a}"' for a in aliases[:3] if len(a) >= 4]
    if not terms:
        return ""
    names = terms[0] if len(terms) == 1 else "(" + " OR ".join(terms) + ")"
    return f"{names} {CONTEXT} sourcelang:english"


class GdeltRefused(RuntimeError):
    pass


def gdelt_search(query: str, start: pd.Timestamp, end: pd.Timestamp) -> list[dict] | None:
    """Cached GDELT artlist query. Returns None when GDELT kept refusing (rate limit)."""
    key = _hash(f"{query}|{start:%Y%m%d}|{end:%Y%m%d}")
    path = GDELT_DIR / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    params = {"query": query, "mode": "artlist", "format": "json", "maxrecords": 250,
              "sort": "hybridrel", "startdatetime": f"{start:%Y%m%d}000000",
              "enddatetime": f"{end:%Y%m%d}235959"}
    for attempt in range(4):
        time.sleep(GDELT_DELAY)
        try:
            r = http().get(GDELT_URL, params=params, timeout=60)
        except requests.RequestException:
            continue
        body = r.text.strip()
        if r.status_code == 200 and body.startswith("{"):
            arts = json.loads(body).get("articles", [])
            path.write_text(json.dumps(arts), encoding="utf-8")
            return arts
        if r.status_code == 200 and body == "":
            path.write_text("[]", encoding="utf-8")
            return []
        if "limit requests" in body.lower() or r.status_code == 429:
            time.sleep(15 * (attempt + 1))
            continue
        # malformed query etc.: cache the empty result so it is not retried forever
        path.write_text("[]", encoding="utf-8")
        return []
    return None  # refused every attempt; not cached, so a later run retries


def discover_gdelt(targets: pd.DataFrame, limit: int | None = None) -> pd.DataFrame:
    rows = []
    today = pd.Timestamp.today().normalize()
    todo = targets.sort_values("launch_month", ascending=False)
    if limit:
        todo = todo.head(limit)
    refused = 0
    for i, r in enumerate(todo.itertuples(index=False), 1):
        start = max(r.launch_month - pd.DateOffset(months=PRE_MONTHS), GDELT_START)
        end = min(r.launch_month + pd.DateOffset(months=POST_MONTHS + 1) - pd.Timedelta(days=1), today)
        q = _gdelt_query(r.aliases)
        if not q or end <= start:
            continue
        arts = gdelt_search(q, start, end)
        if arts is None:
            refused += 1
            if refused >= 3:
                print(f"  gdelt: rate-limited on {refused} queries in a row; stopping after {i - refused} "
                      "DApps. Results so far are cached; re-run later to continue.")
                break
            continue
        refused = 0
        for a in arts:
            rows.append({"slug": r.slug, "alias": r.aliases[0], "url": a.get("url"),
                         "source_kind": "gdelt", "outlet": a.get("domain"), "title": a.get("title"),
                         "seen": pd.to_datetime(a.get("seendate"), format="%Y%m%dT%H%M%SZ",
                                                errors="coerce")})
        if i % 25 == 0:
            print(f"  gdelt: {i}/{len(todo)} DApps, {len(rows):,} hits", flush=True)
    return pd.DataFrame(rows)


def discover_gnews(targets: pd.DataFrame, limit: int | None = None) -> pd.DataFrame:
    import feedparser
    rows = []
    todo = targets.sort_values("launch_month", ascending=False)
    if limit:
        todo = todo.head(limit)
    for r in todo.itertuples(index=False):
        q = quote(f'"{r.aliases[0]}" crypto')
        try:
            resp = http().get(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en",
                              timeout=TIMEOUT)
        except requests.RequestException:
            continue
        time.sleep(1.5)
        for e in feedparser.parse(resp.content).entries:
            rows.append({"slug": r.slug, "alias": r.aliases[0], "url": e.get("link"),
                         "source_kind": "gnews",
                         "outlet": (e.get("source") or {}).get("title"),
                         "title": e.get("title"),
                         "seen": pd.to_datetime(e.get("published"), errors="coerce", utc=True)})
    out = pd.DataFrame(rows)
    if len(out):
        out["seen"] = pd.to_datetime(out["seen"], utc=True).dt.tz_localize(None)
    return out


# --------------------------------------------------------------------------- #
# Fetching
# --------------------------------------------------------------------------- #
class Robots:
    def __init__(self):
        self.cache: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.lock = threading.Lock()

    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        with self.lock:
            rp = self.cache.get(base, "missing")
        if rp == "missing":
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = http().get(base + "/robots.txt", timeout=15)
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                elif r.status_code in (401, 403):
                    rp = None  # robots itself blocked: treat as disallow
                else:
                    rp.parse([])  # no robots.txt: allowed
            except requests.RequestException:
                rp.parse([])
            with self.lock:
                self.cache[base] = rp
        if rp is None:
            return False
        return rp.can_fetch(USER_AGENT, url)


def text_path(url: str) -> Path:
    return TEXT_DIR / f"{_hash(url)}.json"


def fetch_one(url: str, robots: Robots) -> dict:
    import trafilatura
    rec = {"url": url, "status": "", "title": None, "date": None, "text": ""}
    if not robots.allowed(url):
        rec["status"] = "robots_disallow"
        return rec
    try:
        r = http().get(url, timeout=TIMEOUT, stream=True, allow_redirects=True)
        ctype = r.headers.get("Content-Type", "")
        if r.status_code != 200:
            rec["status"] = f"http_{r.status_code}"
            return rec
        if "html" not in ctype:
            rec["status"] = "not_html"
            return rec
        raw = r.raw.read(MAX_BYTES + 1, decode_content=True)
        if len(raw) > MAX_BYTES:
            rec["status"] = "too_large"
            return rec
        html = raw.decode(r.encoding or "utf-8", errors="replace")
    except requests.RequestException as e:
        rec["status"] = f"error_{type(e).__name__}"
        return rec
    ext = trafilatura.extract(html, output_format="json", with_metadata=True,
                              include_comments=False, include_tables=False, url=url)
    if not ext:
        rec["status"] = "no_text"
        return rec
    j = json.loads(ext)
    rec.update(status="ok", title=j.get("title"), date=j.get("date"), text=j.get("text") or "")
    return rec


def fetch_all(urls: list[str], max_fetch: int | None = None) -> None:
    todo = [u for u in dict.fromkeys(urls)
            if isinstance(u, str) and u.startswith("http") and domain_of(u) not in SKIP_DOMAINS
            and not text_path(u).exists()]
    if max_fetch:
        todo = todo[:max_fetch]
    by_domain: dict[str, list[str]] = defaultdict(list)
    for u in todo:
        by_domain[domain_of(u)].append(u)
    print(f"fetching {len(todo):,} URLs across {len(by_domain):,} domains "
          f"({WORKERS} domains in parallel, {DOMAIN_DELAY:.0f}s between requests per domain)")
    robots = Robots()
    done = [0]
    lock = threading.Lock()
    t0 = time.time()

    def work(domain_urls):
        for u in domain_urls:
            rec = fetch_one(u, robots)
            text_path(u).write_text(json.dumps(rec), encoding="utf-8")
            with lock:
                done[0] += 1
                if done[0] % 250 == 0:
                    print(f"  fetched {done[0]:,}/{len(todo):,} ({time.time() - t0:.0f}s)", flush=True)
            if rec["status"] in ("http_403", "http_429", "http_503", "robots_disallow"):
                # the site is refusing automated access: stop asking it this run
                if rec["status"] != "robots_disallow":
                    with lock:
                        done[0] += len(domain_urls) - domain_urls.index(u) - 1
                    return
            time.sleep(DOMAIN_DELAY)

    # biggest domains first so the long queues start early
    queues = sorted(by_domain.values(), key=len, reverse=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(work, queues))
    print(f"fetch done in {time.time() - t0:.0f}s")


# --------------------------------------------------------------------------- #
# Build the per-(DApp, article) table
# --------------------------------------------------------------------------- #
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")


def dapp_sentences(text: str, rx: re.Pattern, n: int = 5) -> tuple[list[str], int]:
    sents = _SENT_SPLIT.split(text or "")
    hits = [s.strip() for s in sents if rx.search(s)]
    return hits[:n], len(hits)


def build(targets: pd.DataFrame) -> pd.DataFrame:
    cand = pd.read_csv(CANDIDATES_CSV, parse_dates=["seen"])
    rx_by_slug = {r.slug: alias_regex(r.aliases) for r in targets.itertuples(index=False)}
    rows = []
    for r in cand.itertuples(index=False):
        rx = rx_by_slug.get(r.slug)
        if rx is None or not isinstance(r.url, str):
            continue
        p = text_path(r.url)
        rec = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"status": "not_fetched"}
        text = rec.get("text") or ""
        real_title = rec.get("title") or (r.title if r.source_kind in ("gdelt", "gnews") else None)
        title = real_title or r.title
        sents, n_body = dapp_sentences(text, rx)
        n_title = 1 if isinstance(title, str) and rx.search(title) else 0
        # GDELT/Google hits must actually name the DApp; corpus rows were already matched
        if r.source_kind != "corpus" and n_title + n_body == 0 and rec.get("status") == "ok":
            continue
        published = pd.to_datetime(rec.get("date"), errors="coerce") if rec.get("date") else pd.NaT
        if pd.isna(published):
            published = r.seen
        dapp_text = " ".join(([str(title)] if isinstance(title, str) else []) + sents)[:1500]
        rows.append({
            "slug": r.slug, "alias": r.alias, "url": r.url, "domain": domain_of(r.url),
            "source_kind": r.source_kind, "published": published,
            "month": pd.Timestamp(published).strftime("%Y-%m") if pd.notna(published) else None,
            "title": title, "title_is_real": bool(real_title),
            "n_alias_hits": n_title + n_body, "text_chars": len(text),
            "dapp_text": dapp_text, "fetch_status": rec.get("status"),
        })
    out = pd.DataFrame(rows).drop_duplicates(["slug", "url"])
    out.to_csv(OUT_CSV, index=False)
    print(f"saved {OUT_CSV.name}: {len(out):,} DApp-article rows, {out['slug'].nunique()} DApps")
    print(out.groupby("source_kind")["fetch_status"].value_counts().unstack(fill_value=0).to_string())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--discover", nargs="*", choices=["corpus", "gdelt", "gnews"])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--all", action="store_true", help="discover corpus+gdelt, fetch, build")
    ap.add_argument("--limit", type=int, help="only the N most recent DApps (discovery)")
    ap.add_argument("--max-fetch", type=int)
    args = ap.parse_args()
    targets = load_targets()
    disc = ["corpus", "gdelt"] if args.all else (args.discover or [])
    if disc:
        parts = []
        if CANDIDATES_CSV.exists():
            parts.append(pd.read_csv(CANDIDATES_CSV, parse_dates=["seen"]))
        fns = {"corpus": lambda: discover_corpus(), "gdelt": lambda: discover_gdelt(targets, args.limit),
               "gnews": lambda: discover_gnews(targets, args.limit)}
        for d in disc:
            print(f"discover: {d}")
            parts.append(fns[d]())
        cand = pd.concat(parts, ignore_index=True).drop_duplicates(["slug", "url"])
        cand.to_csv(CANDIDATES_CSV, index=False)
        print(f"saved {CANDIDATES_CSV.name}: {len(cand):,} candidates "
              f"({cand['source_kind'].value_counts().to_dict()})")
    if args.fetch or args.all:
        cand = pd.read_csv(CANDIDATES_CSV)
        cand = cand[cand["source_kind"] != "gnews"]
        fetch_all(cand["url"].tolist(), args.max_fetch)
    if args.build or args.all:
        build(targets)


if __name__ == "__main__":
    main()
