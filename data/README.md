# Catalog data and provenance

The current Compose app has **13,341 listings across fourteen normalized categories**. Product names/prices are sourced observations; availability and checkout are local mock behavior, not a live retailer connection.

| File | Records | Basis |
|---|---:|---|
| `walmart_catalog.json` | 13,229 | Direct USD listing prices and product titles from PromptCloud's 2019 retail snapshot |
| `market_catalog.json` | 96 | USDA advertised produce-price observations, Nov 20, 2026 |
| `retail_catalog.json` | 16 | Historical UCI product records with explicitly illustrative USD conversion |

## Public retail snapshot

Publisher: PromptCloud. Dataset: **Walmart Product Data 2019**, version **1**. Primary source: https://www.kaggle.com/datasets/promptcloud/walmart-product-data-2019 . Kaggle's public metadata declares **CC0: Public Domain**; the fetched license/version metadata is retained in `sources/kaggle-license-metadata.json`.

The original archive has 30,000 rows. The importer selects everyday categories, finite positive prices and source-available rows, and consolidates duplicate product URLs to their latest observation. Sports, health and other out-of-scope roots are not imported. Names, brand, category, original USD sale price, source date and product URL are preserved. Customer/location fields and raw descriptions are not imported. There is no scraping of current stores, retailer login, private API or live stock polling.

`source.packageUnits`, weights and volumes are parsed from titles where explicit. They are not verified warehouse dimensions. Unknown capacities remain unknown; no density or individual produce-piece weight is invented. Product/category inconsistencies in the original dataset are not a guarantee of current retailer classification. Search uses product-name evidence conservatively and requires an explicit user instruction before proposing a different product as the new request.

Reproduce using the original archive:

```bash
curl -fL 'https://www.kaggle.com/api/v1/datasets/download/promptcloud/walmart-product-data-2019' \
  -o /tmp/walmart-product-data-2019.zip
python scripts/import_walmart.py /tmp/walmart-product-data-2019.zip
```

`sources/walmart-provenance.json` records archive/catalog SHA-256, selection rules, imported counts and category counts. The filtered product excerpt is bundled; the 30,000-row download is not required to run the app.

## USDA produce observations

USDA AMS, *Weekly Grocery Store Specialty Crops Feature Activity*, November 20, 2026. Original report: `sources/usda-retail.pdf`. URL/hash: `sources/provenance.json`. Current-week columns on pages 4–9 and 24 are parsed; missing current prices are not filled with last-week values.

The importer includes explicit lb/oz fruit/vegetable packages and per-pound grapes/bananas offered as app-defined 1 lb portions. One serving = 150 g and the November-selection filter are application assumptions, not report fields. These are national advertised-price averages, not manufacturer SKUs, store quotes or inventory guarantees.

```bash
python -m pip install -r requirements-data.txt
python scripts/import_market.py
```

## UCI historical products

Chen, D. (2015), *Online Retail*, UCI: https://doi.org/10.24432/C5BW33 . License: **CC BY 4.0**. `sources/uci-provenance.json` records selection and source/archive hashes. Only product fields from sixteen selected stock codes are retained; no customer IDs, invoice numbers, locations or full transactions are bundled.

USD prices are **illustrative**: original historical GBP × fixed scenario rate 1.25, rounded half-up to cents. This is not a current exchange rate or current store quote. Pack counts are parsed from source descriptions; a glove unit represents one pair as a demo convention.

To reproduce, download https://archive.ics.uci.edu/static/public/352/online+retail.zip and run `python scripts/import_retail.py /path/to/online+retail.zip` with optional `openpyxl` installed.

## Fixtures and attribution

`catalog.json` is the old sixteen-product synthetic fixture, used only for isolated baseline tests and explicit preview. Model-wording cases are hand-authored test inputs, not collected customer behavior. Shoppers/payment references/orders are fictional local test artifacts; OAuth authentication itself is real.

Original app code is MIT licensed. Dataset attributions/licenses above remain separate. The app is independent of Walmart and does not imply retailer endorsement or current inventory access.


Package-size correction: the current importer retains source count and reported size but marks the listing total unspecified when a count-only or nested pack title does not establish size per item versus total. These records remain purchasable by listing/package count; their uncertain sizes do not become authoritative weight/volume capacities. Explicit “each” or “total” bindings remain supported. Re-import used the exact recorded source-archive SHA-256; names, prices, IDs and catalog/category counts are unchanged. This corrects size metadata in 228 records, including 225 now explicitly uncertain cases; raw source titles remain visible. Unusual source titles still have not been manually audited in full.
