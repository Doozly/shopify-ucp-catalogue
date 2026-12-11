#!/usr/bin/env python3
"""
Export the FULL product catalogue of a Shopify store to CSV using the
Shopify Storefront GraphQL API (cursor paging, 250 per page, no 1000 cap).

This is the clean route for stores (JB Hi-Fi, Good Games, Gameology) that
block /products.json with "429 local_rate_limited": their public Storefront
API still works and is paginated.

Stdlib only.

Usage:
    python3 fetch_storefront.py goodgames
    python3 fetch_storefront.py jbhifi --out jbhifi.csv
    python3 fetch_storefront.py --url https://www.example.com --token <token> --out x.csv

The Storefront access token is read from the store's own homepage; pass
--token to override. Page size is 250 (Storefront max).
"""

import argparse
import csv
import json
import re
import sys
import time
import urllib.request
import urllib.error

STORES = {
    "goodgames": "https://www.goodgames.com.au",
    "gameology": "https://www.gameology.com.au",
    "jbhifi": "https://www.jbhifi.com.au",
}
API_VERSION = "2024-10"
COLS = ["id", "title", "handle", "url", "vendor", "product_type",
        "price_min_aud", "price_max_aud", "available", "sku", "image",
        "tags", "created_at"]

QUERY = """
query($cursor: String, $n: Int!) {
  products(first: $n, after: $cursor) {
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


def get_token(base_url):
    req = urllib.request.Request(base_url + "/",
                                 headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
    m = re.search(r'accessToken"\s*:\s*"([A-Za-z0-9_-]{16,})"', html)
    if not m:
        raise RuntimeError("could not find a Storefront access token on the homepage")
    return m.group(1)


def gql(base_url, token, cursor, n, retries=5):
    body = json.dumps({"query": QUERY, "variables": {"cursor": cursor, "n": n}}).encode()
    req = urllib.request.Request(
        f"{base_url}/api/{API_VERSION}/graphql.json", data=body,
        headers={"Content-Type": "application/json",
                 "X-Shopify-Storefront-Access-Token": token,
                 "Accept": "application/json",
                 "User-Agent": "Mozilla/5.0"})
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
            if data.get("errors"):
                throttled = any((e.get("extensions", {}) or {}).get("code") == "THROTTLED"
                                for e in data["errors"])
                if throttled and attempt < retries:
                    time.sleep(2 * attempt); continue
                raise RuntimeError(f"GraphQL errors: {data['errors']}")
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


def flatten(node, base_url):
    variants = (((node.get("variants") or {}).get("edges")) or [])
    sku = ""
    if variants:
        sku = (variants[0].get("node") or {}).get("sku") or ""
    images = (((node.get("images") or {}).get("edges")) or [])
    image = images[0]["node"]["url"] if images else ""
    return {
        "id": node.get("id", ""),
        "title": node.get("title", ""),
        "handle": node.get("handle", ""),
        "url": base_url.rstrip("/") + "/products/" + str(node.get("handle", "")),
        "vendor": node.get("vendor", ""),
        "product_type": node.get("productType", ""),
        "price_min_aud": money(node, "minVariantPrice"),
        "price_max_aud": money(node, "maxVariantPrice"),
        "available": node.get("availableForSale", ""),
        "sku": sku,
        "image": image,
        "tags": "; ".join(node.get("tags") or []),
        "created_at": (node.get("createdAt") or "")[:10],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("store", nargs="?", choices=sorted(STORES))
    ap.add_argument("--url")
    ap.add_argument("--token")
    ap.add_argument("--out")
    ap.add_argument("--page-size", type=int, default=250)
    ap.add_argument("--max-pages", type=int, default=5000)
    args = ap.parse_args()

    if args.url:
        base_url, name = args.url, "custom"
    elif args.store:
        base_url, name = STORES[args.store], args.store
    else:
        ap.error("give a store name or --url")

    token = args.token or get_token(base_url)
    out = args.out or f"{name}.csv"
    cursor, rows, page, t0 = None, 0, 0, time.time()

    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        while page < args.max_pages:
            page += 1
            conn = gql(base_url, token, cursor, args.page_size)
            edges = conn["edges"]
            for e in edges:
                w.writerow(flatten(e["node"], base_url))
            rows += len(edges)
            pi = conn["pageInfo"]
            print(f"page {page}: {len(edges)} (total {rows})", file=sys.stderr)
            if not pi["hasNextPage"] or not edges:
                break
            cursor = pi["endCursor"]

    print(f"\nDone: {rows} products -> {out}  ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()
