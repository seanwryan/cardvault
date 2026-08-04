# Local Catalog Imports

CardVault supports an **importable local catalog** so Search Catalog can match
real collection cards without scraping websites or redistributing proprietary
checklists.

## Catalog data vs valuation data

| Concern | Source |
| --- | --- |
| Card identity (player, set, number, team) | Catalog providers (`mock`, `local`, `combined`) |
| Estimated market value | Pricing providers (currently `mock` only) |

Local catalog identification **never invents pricing**. If a card is found in
the local catalog but no pricing source exists, valuation returns unavailable.

## CSV schema

Required columns:

- `sport`
- `season`
- `manufacturer`
- `product_name`
- `card_number`
- `player_name`
- `source_name`

Optional columns include `year`, `release_name`, `team`, `subset`, `parallel`,
`rookie_card`, `autograph`, `memorabilia`, `variation`, `notes`, `source_url`,
`source_date`, and `source_record_id`.

Booleans accept: `true/false`, `yes/no`, `1/0` (case-insensitive).

API: `GET /api/catalog/schema`

## Import validation & idempotency

1. `POST /api/catalog/imports/validate` — dry run, no writes
2. `POST /api/catalog/imports?confirm=true` — persist valid new rows

Duplicates are detected by:

`sport + season + manufacturer + product_name + card_number + player_name + subset + parallel + variation`

Re-importing the same source data skips existing rows (idempotent).

Partial failures are reported with row-level error messages. Valid rows can
still import.

## Provider selection

`CATALOG_PROVIDER`:

- `mock` — seeded development cards only
- `local` — imported checklist rows only
- `combined` (**default**) — local first, then mock; deduped; each result shows its provider

## Development sample

```text
backend/data/catalog_examples/2025-26_topps_nba_hoops_sample.csv
```

This is a **limited development sample**, not a complete official checklist.

After importing it, this search should match:

`2025-26 Topps NBA Hoops Mitchell Robinson 148`

## Future official / licensed sources

Add a new provider class implementing `CardCatalogProvider`, map vendor payloads
into the normalized `CatalogCard` model, and register it in
`card_catalog/service.py`. Do not scrape. Do not commit paid credentials.

## Policy

CardVault does **not** scrape websites or redistribute proprietary checklists.
Users supply their own licensed or personally compiled data.
