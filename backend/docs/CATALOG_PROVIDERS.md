# Catalog Providers & Valuation

CardVault uses a **provider abstraction** so catalog search and pricing are not
tied to a single vendor.

## Architecture

```text
app/integrations/
  card_catalog/
    base.py      # CatalogCard + CardCatalogProvider ABC
    mock.py      # Deterministic development provider
    service.py   # Provider selection + search/get helpers
  pricing/
    base.py      # ValuationRequest/Result + PricingProvider ABC
    mock.py      # Deterministic valuation tiers
    service.py   # Provider selection + valuation helpers
```

API routes under `/api/catalog/*` always return **normalized** models. Provider
raw payloads never reach the frontend.

## Normalized catalog model

Each catalog match includes:

- `provider` / `provider_card_id`
- identity fields (`sport`, `player_name`, `year`, `manufacturer`, `set_name`, `card_number`, …)
- feature flags (`rookie_card`, `autograph`, `memorabilia`)
- optional `image_url`
- optional `available_price_estimates` (illustrative tiers only)

## Valuation flow

1. User selects a catalog card in Add Card.
2. User optionally sets condition / grading company / grade.
3. UI calls `GET /api/catalog/cards/{provider}/{id}/valuation`.
4. User reviews the estimate and clicks **Apply Estimate** (never auto-applied).
5. Create payload stores:
   - `estimated_value`
   - `valuation_source`
   - `valuation_updated_at`
   - `valuation_confidence`
   - `valuation_is_manual=false`

## Manual override behavior

- If the user edits `estimated_value` after applying a provider estimate, the
  frontend marks `valuation_is_manual=true`.
- On update, changing `estimated_value` without explicit provider provenance
  marks the value as manual on the backend.
- Provider estimates never silently overwrite a manual value.

## Adding a future provider

1. Implement `CardCatalogProvider` and/or `PricingProvider`.
2. Register it in `card_catalog/service.py` and `pricing/service.py`.
3. Select it via `CATALOG_PROVIDER` / `PRICING_PROVIDER` env vars.
4. Keep mapping vendor responses into the normalized models in `base.py`.

Do **not** add real paid-provider credentials to the repository.

## Important disclaimer

All valuations are **estimates** for inventory tracking. They are not guaranteed
market values, live quotes, or financial advice.
