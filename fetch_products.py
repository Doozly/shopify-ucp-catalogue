#!/usr/bin/env python3
"""
Fetch the full product catalogue from a Shopify store that exposes the
UCP MCP endpoint (e.g. JB Hi-Fi, Good Games, Gameology), then write CSV.

Stdlib only - no pip installs needed.

Usage:
    python3 fetch_products.py goodgames
    python3 fetch_products.py gameology --max-pages 10
    python3 fetch_products.py jbhifi --out jbhifi.csv
    python3 fetch_products.py --url https://www.example.com --out example.csv

Options:
    --limit N        products per request (server caps at 250; default 250)
    --max-pages N    safety stop (default 1000 -> up to 250,000 products)
    --out FILE       output CSV path (default <store>.csv)
    --available-only default on; pass --include-oos to also keep out-of-stock
"""

import argparse
import csv
import json
import sys
import time
import urllib.request
import urllib.error

PROFILE = ("https://gist.githack.com/Galareian/"
           "ec04162d60f2cf511e62b953f85c8683/raw/jbhifi-ucp-profile.json")

STORES = {
    "goodgames": "https://www.goodgames.com.au",
    "gameology": "https://www.gameology.com.au",
    "jbhifi": "https://www.jbhifi.com.au",
}

COLUMNS = ["id", "title", "handle", "url", "price_aud", "max_price_aud",
           "in_stock", "skus", "image", "collections", "tag_list"]


def _post(url, payload, timeout=60, retries=4):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "Mozilla/5.0",
    })
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            if attempt == retries:
                raise
            wait = 2 ** attempt
            print(f"  request failed ({e}); retrying in {wait}s "
                  f"[{attempt}/{retries}]", file=sys.stderr)
            time.sleep(wait)


def fetch_page(base_url, cursor, limit, available):
    catalog = {"query": "*",
               "pagination": {"limit": limit},
               "context": {"address_country": "AU", "currency": "AUD",
                           "language": "en-AU"}}
    if cursor:
        catalog["pagination"]["cursor"] = cursor
    if not available:
        catalog["filters"] = {"available": False}

    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "search_catalog",
                          "arguments": {"meta": {"ucp-agent": {"profile": PROFILE}},
                                        "catalog": catalog}}}
    r = _post(base_url.rstrip("/") + "/api/ucp/mcp", payload)
    if "error" in r:
        raise RuntimeError(f"API error: {r['error']}")
    inner = json.loads(r["result"]["content"][0]["text"])
    return inner["products"], inner["pagination"]


def money(rng, which):
    try:
        return round(rng[which]["amount"] / 100, 2)
    except (KeyError, TypeError, ZeroDivisionError):
        return ""


def flatten(p, base_url):
    variants = p.get("variants") or []
    prices = [v.get("price", {}).get("amount") for v in variants
              if isinstance(v.get("price"), dict)]
    prices = [x for x in prices if isinstance(x, (int, float))]
    in_stock = any(v.get("availability", {}).get("available") for v in variants)
    skus = ", ".join(v.get("sku") or "" for v in variants)
    media = p.get("media") or []
    image = media[0].get("url", "") if media else ""
    colls = "; ".join(c.get("title", "") for c in (p.get("collections") or []))
    tags = "; ".join(p.get("tags") or [])
    pr = p.get("price_range", {})
    return {
        "id": p.get("id", ""),
        "title": p.get("title", ""),
        "handle": p.get("handle", ""),
        "url": base_url.rstrip("/") + "/products/" + str(p.get("handle", "")),
        "price_aud": money(pr, "min") if prices == [] else round(min(prices) / 100, 2),
        "max_price_aud": money(pr, "max") if prices == [] else round(max(prices) / 100, 2),
        "in_stock": in_stock,
        "skus": skus,
        "image": image,
        "collections": colls,
        "tag_list": tags,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("store", nargs="?", choices=sorted(STORES))
    ap.add_argument("--url", help="custom store root URL")
    ap.add_argument("--limit", type=int, default=250)
    ap.add_argument("--max-pages", type=int, default=1000)
    ap.add_argument("--out", help="output CSV path")
    ap.add_argument("--include-oos", action="store_true",
                    help="include out-of-stock items too")
    args = ap.parse_args()

    if args.url:
        base_url = args.url
        name = "custom"
    elif args.store:
        base_url = STORES[args.store]
        name = args.store
    else:
        ap.error("give a store name or --url")

    out = args.out or f"{name}.csv"
    cursor = None
    rows = 0
    page = 0
    t0 = time.time()

    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        while page < args.max_pages:
            page += 1
            products, pag = fetch_page(base_url, cursor, args.limit,
                                       available=not args.include_oos)
            for p in products:
                writer.writerow(flatten(p, base_url))
            rows += len(products)
            print(f"page {page}: {len(products)} products (total {rows})",
                  file=sys.stderr)
            if not pag.get("has_next_page") or not products:
                break
            cursor = pag.get("cursor")

    dt = time.time() - t0
    print(f"\nDone: {rows} products -> {out}  ({dt:.1f}s)")


if __name__ == "__main__":
    main()
