// =====================================================================
// Shopify "all products" paginated loader for Excel / Power BI
// Endpoint used:  {BaseUrl}/collections/all/products.json?limit=250&page=N
//
// HOW TO USE IN EXCEL
//   1. Data  ->  Get Data  ->  From Other Sources  ->  Blank Query
//   2. Home  ->  Advanced Editor
//   3. Delete what's there, paste EVERYTHING below, click Done.
//
// Change the three settings in the "Settings" block, then Close & Load.
// =====================================================================
let
    // ----------------------- Settings ---------------------------------
    BaseUrl  = "https://www.jbhifi.com.au",   // store root, no trailing slash
    Path     = "/collections/all/products.json",
    Limit    = 250,      // Shopify max per request
    MaxPages = 1000,     // safety stop (1000 * 250 = 250k products)
    // ------------------------------------------------------------------

    // Fetch one page, return its list of product records (empty list = done)
    GetPage = (page as number) as list =>
        let
            response = Web.Contents(
                BaseUrl,
                [
                    RelativePath = Path,
                    Query = [
                        limit = Number.ToText(Limit),
                        page  = Number.ToText(page)
                    ],
                    Headers = [ #"User-Agent" = "Mozilla/5.0" ]
                ]
            ),
            json     = Json.Document(response),
            products = try json[products] otherwise {}
        in
            products,

    // Page 1, 2, 3 ... fetching each once, stopping on empty or MaxPages
    Pages = List.Generate(
        () => [Page = 1, Data = GetPage(1)],
        each [Page] <= MaxPages and List.Count([Data]) > 0,
        each [Page = [Page] + 1, Data = GetPage([Page] + 1)],
        each [Data]
    ),

    // Flatten list-of-lists into one list of products
    AllProducts = List.Combine(Pages),

    // Turn into a table, one row per product
    AsTable = Table.FromList(AllProducts, Splitter.SplitByNothing(), {"Product"}),

    Expanded = Table.ExpandRecordColumn(
        AsTable, "Product",
        {"id", "title", "handle", "product_type", "vendor", "tags", "variants", "images"},
        {"id", "title", "handle", "product_type", "vendor", "tags", "variants", "images"}
    ),

    // --- Convenience columns for a catalogue -------------------------
    WithUrl = Table.AddColumn(Expanded, "url",
        each BaseUrl & "/products/" & Text.From([handle]), type text),

    WithPrice = Table.AddColumn(WithUrl, "min_price",
        each try List.Min(List.Transform([variants],
            (v) => Number.FromText(v[price]))) otherwise null, type number),

    WithMaxPrice = Table.AddColumn(WithPrice, "max_price",
        each try List.Max(List.Transform([variants],
            (v) => Number.FromText(v[price]))) otherwise null, type number),

    WithSkuCount = Table.AddColumn(WithMaxPrice, "variant_count",
        each try List.Count([variants]) otherwise 0, Int64.Type),

    // Drop the heavy nested columns if you don't need them
    Result = Table.RemoveColumns(WithSkuCount, {"variants", "images"})
in
    Result
