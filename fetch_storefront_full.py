#!/usr/bin/env python3
"""
FULL export of a Shopify store's catalogue to CSV via the Storefront API,
working around Shopify's "25000 items" pagination limit by partitioning the
query on created_at date ranges (recursively), and de-duplicating by id.

Usage:
    python3 fetch_storefront_full.py goodgames
    python3 fetch_storefront_full.py jbhifi --out jbhifi.csv
"""

import argparse
import csv
import json
import re
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta

STORES = {
    "goodgames": "https://www.goodgames.com.au",
    "gameology": "https://www.gameology.com.au",
    "jbhifi": "https://www.jbhifi.com.au",
}
API_VERSION = "2024-10"
PAGE = 250
COLS = ["id", "title", "handle", "url", "vendor", "product_type",
        "price_min_aud", "price_max_aud", "available", "sku", "image",
        "tags", "created_at"]

QUERY = """
query($cursor: String, $n: Int!, $q: String) {
  products(first: $n, after: $cursor, query: $q) {
    pageInfo { hasNextPage endCursor }
    edges { node {
      id title handle vendor productType tags availableForSale createdAt
      priceRange {
        minVariantPrice { amount currencyCode }
        maxVariantPrice { amount currencyCode }
      }
      images(first: 1) { edges { node { url } } }
      variants(first: 1) { edges { node { sku availableForSale } } }
    } }
  }
}
"""


class LimitReached(Exception):
    pass


def get_token(base):
    req = urllib.request.Request(base + "/", headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
    m = re.search(r'accessToken"\s*:\s*"([A-Za-z0-9_-]{16,})"', html)
    if not m:
        raise RuntimeError("no Storefront access token found on homepage")
    return m.group(1)


def gql(base, token, cursor, q, retries=5):
    body = json.dumps({"query": QUERY,
                       "variables": {"cursor": cursor, "n": PAGE, "q": q}}).encode()
    req = urllib.request.Request(
        f"{base}/api/{API_VERSION}/graphql.json", data=body,
        headers={"Content-Type": "application/json",
                 "X-Shopify-Storefront-Access-Token": token,
                 "Accept": "application/json", "User-Agent": "Mozilla/5.0"})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
            if data.get("errors"):
                msg = json.dumps(data["errors"])
                if "25000 items" in msg:
                    raise LimitReached()
                if "THROTTLED" in msg and attempt < retries:
                    time.sleep(2 * attempt); continue
                raise RuntimeError(f"GraphQL errors: {msg[:300]}")
            return data["data"]["products"]
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries:
                time.sleep(5 * attempt); continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < retries:
                time.sleep(2 * attempt); continue
            raise


def money(node, key):
    try:
        return round(float(node["priceRange"][key]["amount"]), 2)
    except (KeyError, TypeError, ValueError):
        return ""


def flatten(node, base):
    v = (((node.get("variants") or {}).get("edges")) or [])
    sku = (v[0]["node"].get("sku") or "") if v else ""
    imgs = (((node.get("images") or {}).get("edges")) or [])
    image = imgs[0]["node"]["url"] if imgs else ""
    return {
        "id": node.get("id", ""), "title": node.get("title", ""),
        "handle": node.get("handle", ""),
        "url": base.rstrip("/") + "/products/" + str(node.get("handle", "")),
        "vendor": node.get("vendor", ""), "product_type": node.get("productType", ""),
        "price_min_aud": money(node, "minVariantPrice"),
        "price_max_aud": money(node, "maxVariantPrice"),
        "available": node.get("availableForSale", ""), "sku": sku,
        "image": image, "tags": "; ".join(node.get("tags") or []),
        "created_at": (node.get("createdAt") or "")[:10],
    }


def page_all(base, token, q):
    cursor, rows, page = None, [], 0
    while True:
        page += 1
        conn = gql(base, token, cursor, q)
        edges = conn["edges"]
        for e in edges:
            rows.append(flatten(e["node"], base))
        if not conn["pageInfo"]["hasNextPage"] or not edges:
            return rows
        cursor = conn["pageInfo"]["endCursor"]


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def dump(base, token, start, end, seen, depth=0):
    q = f"created_at:>={fmt(start)} created_at:<{fmt(end)}"
    try:
        rows = page_all(base, token, q)
    except LimitReached:
        if end - start <= timedelta(hours=1):
            raise RuntimeError(f"even 1h partition has >25000 items: {q}")
        mid = start + (end - start) / 2
        mid = mid.replace(minute=0, second=0, microsecond=0) if (end - start) > timedelta(days=3) else mid
        dump(base, token, start, mid, seen, depth + 1)
        dump(base, token, mid, end, seen, depth + 1)
        return
    for r in rows:
        seen[r["id"]] = r
    print(f"  {start:%Y-%m-%d}..{end:%Y-%m-%d}: {len(rows)} (unique total {len(seen)})",
          file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("store", nargs="?", choices=sorted(STORES))
    ap.add_argument("--url")
    ap.add_argument("--token")
    ap.add_argument("--out")
    args = ap.parse_args()
    if args.url:
        base, name = args.url, "custom"
    elif args.store:
        base, name = STORES[args.store], args.store
    else:
        ap.error("give a store name or --url")

    token = args.token or get_token(base)
    out = args.out or f"{name}.csv"
    seen = {}
    t0 = time.time()
    start = datetime(2010, 1, 1)
    end = datetime(2027, 1, 1)
    dump(base, token, start, end, seen)

    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in seen.values():
            w.writerow(r)
    print(f"\nDone: {len(seen)} unique products -> {out}  ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()
