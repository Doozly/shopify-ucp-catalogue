SHOPIFY PRODUCT CATALOGUE — FILE PACK
=====================================

Shopify stores confirmed here:
  * Good Games   — https://www.goodgames.com.au
  * Gameology    — https://www.gameology.com.au
  * JB Hi-Fi     — https://www.jbhifi.com.au   (already known)

NOT Shopify (for the record):
  * EB Games (ebgames.com.au)  — custom platform, behind Cloudflare
  * Sanity (sanity.com.au)     — custom
  * Jacksons (jacksons.com.au) — Magento / Adobe Commerce (art supplies)
  * Magshop (magshop.com.au)   — custom magazine store

All three Shopify stores block the standard /products.json with
"429 local_rate_limited". The working data source is the store's
UCP MCP endpoint:  <store>/api/ucp/mcp  (tool: search_catalog, cursor paging).

---------------------------------------------------------------------------
WHAT'S IN THIS FOLDER
---------------------------------------------------------------------------
fetch_products.py            Refresh the catalogue from any store -> CSV.
                             Needs only Python 3 (no pip packages).

goodgames.xlsx / .ods        Catalogue workbooks for Good Games.
gameology.xlsx / .ods        Catalogue workbooks for Gameology.
jbhifi.xlsx    / .ods        Catalogue workbooks for JB Hi-Fi.

  Each workbook has sheets:
    Products        header + first 250 products (a live sample)
    Config          store URL, profile URL, limit
    Power Query (M) full M code you can paste into Excel
    How to use      instructions

shopify_ucp_products_powerquery.pq        Generic Power Query (change BaseUrl)
shopify_ucp_products_goodgames.pq         Power Query preset - Good Games
shopify_ucp_products_gameology.pq         Power Query preset - Gameology
shopify_ucp_products_jbhifi.pq            Power Query preset - JB Hi-Fi
shopify_products_powerquery.pq            Standard Shopify /products.json
                                          (works on normal Shopify stores;
                                           NOT on the three above - they 429)

---------------------------------------------------------------------------
REFRESH THE DATA
---------------------------------------------------------------------------
Option A - any app (LibreOffice / OpenOffice / Excel):

    python3 fetch_products.py goodgames
    python3 fetch_products.py gameology --out gameology.csv
    python3 fetch_products.py jbhifi --max-pages 20     # quick test
    python3 fetch_products.py --url https://www.somestore.com --out s.csv

  Writes <store>.csv with columns:
    id,title,handle,url,price_aud,max_price_aud,in_stock,skus,image,
    collections,tag_list

  Then in the workbook: delete the Products sheet contents and import the CSV
  (Excel: Data > From Text/CSV;  Calc: Sheet > Insert Sheet from File).

Option B - live, refreshable, inside Microsoft Excel only:

  1. Open one of the .xlsx files.
  2. Data > Get Data > From Other Sources > Blank Query.
  3. Home > Advanced Editor. Delete the stub, paste the code from the
     "Power Query (M)" sheet (or the matching .pq file), click Done.
  4. Close & Load. The query pages through the whole catalogue (250/request)
     and refreshes on demand.

---------------------------------------------------------------------------
IMPORTANT
---------------------------------------------------------------------------
* Power Query (M) is a Microsoft Excel feature. LibreOffice / OpenOffice Calc
  cannot run it. That is why the .ods files carry the data + the M code, and
  refresh there is done with fetch_products.py (Option A).
* The Profile URL in the Config sheet is fetched by the store during UCP
  discovery. Keep it as-is; it is what unlocks search_catalog.
* Be gentle: fetch pages sequentially (the script already does). The stores
  rate-limit aggressively on other paths.

---------------------------------------------------------------------------
FULL CSV EXPORTS (included in this repo)
---------------------------------------------------------------------------
goodgames.csv   154,417 products   (88 MB)
gameology.csv    31,718 products   (21 MB)
jbhifi.csv      108,631 products   (44 MB)

These were produced with the Storefront GraphQL API, because /products.json
is blocked and the UCP search_catalog tool caps at 1,000 results per query.

Two exporters are included:

  fetch_storefront.py       - Storefront API, cursor paging, 250/page.
                              Fast, but Shopify caps a single query at
                              25,000 items, so use it for small/medium stores.

  fetch_storefront_full.py  - Same API, but partitions on created_at date
                              ranges so it gets the ENTIRE catalogue past the
                              25,000 cap, de-duplicating by product id.
                              Use this for the big stores.

    python3 fetch_storefront_full.py goodgames
    python3 fetch_storefront_full.py jbhifi --out jbhifi.csv

The public Storefront access token is read from each store's homepage
automatically (or pass --token). The raw M/Power Query files are also copied
as .txt alongside the .pq files (same content).
