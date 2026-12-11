// =====================================================================
// Shopify product loader via the store's UCP MCP endpoint (cursor paging)
//
// Works on Shopify stores that block /products.json with
// "429 local_rate_limited" (JB Hi-Fi, Good Games, Gameology ...).
//
// HOW TO USE IN EXCEL
//   Data -> Get Data -> From Other Sources -> Blank Query
//   -> Home -> Advanced Editor -> paste ALL of this -> Done -> Close & Load.
//
// Only change BaseUrl (Settings block) to target another store.
// =====================================================================
let
    // ----------------------- Settings ---------------------------------
    BaseUrl  = "https://www.gameology.com.au",  // no trailing slash
    // Agent profile the store fetches during UCP discovery (public, generic):
    Profile  = "https://gist.githack.com/Galareian/ec04162d60f2cf511e62b953f85c8683/raw/jbhifi-ucp-profile.json",
    Limit    = 250,     // products per request (server caps at 250)
    MaxPages = 1000,    // safety stop
    // ------------------------------------------------------------------

    // Fetch one page by cursor (null = first page). Returns a state record.
    GetPage = (cursor as nullable text, pageNo as number) as record =>
        let
            pagination =
                if cursor = null
                then [ limit = Limit ]
                else [ limit = Limit, cursor = cursor ],
            payload = [
                jsonrpc = "2.0",
                id = 1,
                method = "tools/call",
                params = [
                    name = "search_catalog",
                    arguments = [
                        meta = [ #"ucp-agent" = [ profile = Profile ] ],
                        catalog = [
                            query = "*",
                            pagination = pagination,
                            context = [ address_country = "AU", currency = "AUD", language = "en-AU" ]
                        ]
                    ]
                ]
            ],
            raw = Web.Contents(
                BaseUrl & "/api/ucp/mcp",
                [
                    Content = Json.FromValue(payload),
                    Headers = [
                        #"Content-Type" = "application/json",
                        Accept = "application/json, text/event-stream",
                        #"User-Agent" = "Mozilla/5.0"
                    ]
                ]
            ),
            response = Json.Document(raw),
            inner    = Json.Document(response[result][content]{0}[text]),
            pag      = inner[pagination]
        in
            [
                Products = inner[products],
                Cursor   = pag[cursor],
                HasNext  = pag[has_next_page],
                Page     = pageNo
            ],

    // Walk pages until has_next_page = false (or MaxPages reached)
    Pages = List.Generate(
        () => GetPage(null, 1),
        each [Page] <= MaxPages and List.Count([Products]) > 0,
        each if [HasNext]
             then GetPage([Cursor], [Page] + 1)
             else [ Products = {}, Cursor = null, HasNext = false, Page = [Page] + 1 ],
        each [Products]
    ),

    AllProducts = List.Combine(Pages),
    AsTable     = Table.FromList(AllProducts, Splitter.SplitByNothing(), {"Product"}),

    Expanded = Table.ExpandRecordColumn(
        AsTable, "Product",
        {"id", "title", "handle", "price_range", "tags", "variants", "media", "collections"},
        {"id", "title", "handle", "price_range", "tags", "variants", "media", "collections"}
    ),

    // ---- catalogue-friendly columns ----------------------------------
    WithUrl = Table.AddColumn(Expanded, "url",
        each BaseUrl & "/products/" & Text.From([handle]), type text),

    WithPrice = Table.AddColumn(WithUrl, "price_aud",
        each try ([price_range][min][amount] / 100) otherwise null, type number),

    WithMaxPrice = Table.AddColumn(WithPrice, "max_price_aud",
        each try ([price_range][max][amount] / 100) otherwise null, type number),

    WithInStock = Table.AddColumn(WithMaxPrice, "in_stock",
        each try List.AnyTrue(List.Transform([variants], (v) => v[availability][available] = true)) otherwise false,
        type logical),

    WithSkus = Table.AddColumn(WithInStock, "skus",
        each try Text.Combine(List.Transform([variants],
            (v) => if v[sku] = null then "" else v[sku]), ", ") otherwise null, type text),

    WithImage = Table.AddColumn(WithSkus, "image",
        each try [media]{0}[url] otherwise null, type text),

    WithCollections = Table.AddColumn(WithImage, "collections",
        each try Text.Combine(List.Transform([collections], (c) => c[title]), "; ") otherwise null, type text),

    WithTags = Table.AddColumn(WithCollections, "tag_list",
        each try Text.Combine([tags], "; ") otherwise null, type text),

    Result = Table.RemoveColumns(WithTags,
        {"price_range", "tags", "variants", "media", "collections"})
in
    Result
