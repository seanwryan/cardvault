"""Defensive parsers for CardSight JSON payloads."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, List, Optional

from app.integrations.card_catalog.base import CatalogCard
from app.models.card import Sport


def dig(data: Any, *paths: str) -> Any:
    """Return the first present nested value for dotted path alternatives."""
    if not isinstance(data, dict):
        return None
    for path in paths:
        current: Any = data
        ok = True
        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                ok = False
                break
        if ok and current is not None and current != "":
            return current
    return None


def extract_list(payload: Any) -> List[Any]:
    """Tolerate common list wrappers used by catalog APIs."""
    if payload is None:
        return []
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("data", "results", "items", "cards"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict):
            nested = extract_list(value)
            if nested:
                return nested
    return []


def extract_object(payload: Any) -> Dict[str, Any]:
    """Return a card-like object from common wrappers."""
    if isinstance(payload, dict):
        for key in ("data", "card", "result", "item"):
            value = payload.get(key)
            if isinstance(value, dict):
                return value
        return payload
    return {}


def _as_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return None


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "t", "yes", "y"}


def _as_decimal(value: Any) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if amount <= 0:
        return None
    return amount


def _guess_sport(raw: Dict[str, Any]) -> Sport:
    sport = dig(raw, "sport", "category", "league", "sport_name", "sportName")
    if sport is None:
        return Sport.BASKETBALL
    text = str(sport).strip().lower()
    if "baseball" in text or text in {"mlb", "base"}:
        return Sport.BASEBALL
    if "basketball" in text or text in {"nba", "bball"}:
        return Sport.BASKETBALL
    try:
        return Sport(text)
    except ValueError:
        return Sport.BASKETBALL


def normalize_catalog_card(raw: Any, *, provider: str = "cardsight") -> Optional[CatalogCard]:
    """Map a CardSight-like object into CardVault's normalized catalog card."""
    obj = extract_object(raw)
    if not obj:
        return None

    external_id = _as_str(
        dig(obj, "id", "card_id", "cardId", "uuid", "external_id", "externalId")
    )
    player_name = _as_str(
        dig(obj, "name", "player_name", "playerName", "title", "subject", "player")
    )
    year_label = _as_str(
        dig(
            obj,
            "releaseYear",
            "release_year",
            "year_label",
            "season",
            "release.year",
        )
    )
    year_raw = dig(obj, "year", "release_year", "releaseYear", "release.year")
    year = _as_int(year_raw)
    if year is None and year_label:
        match = str(year_label).strip()
        prefix = match.split("-")[0].split("/")[0].strip()
        year = _as_int(prefix)
    manufacturer = _as_str(
        dig(
            obj,
            "manufacturer",
            "brand",
            "release.manufacturer",
            "set.manufacturer",
            "publisher",
        )
    )
    release_name = _as_str(
        dig(obj, "release_name", "releaseName", "release.name", "product_name", "productName")
    )
    set_name_raw = _as_str(
        dig(
            obj,
            "set_name",
            "setName",
            "set.name",
            "set",
        )
    )
    # Prefer release as the main product identity when both exist.
    set_name = release_name or set_name_raw
    subset = None
    if release_name and set_name_raw and set_name_raw.lower() != release_name.lower():
        subset = set_name_raw

    card_number_raw = _as_str(
        dig(obj, "card_number", "cardNumber", "number", "card_no", "cardNo")
    )
    card_number_available = bool(card_number_raw)
    card_number = card_number_raw or "—"

    if not external_id or not player_name:
        return None

    provider_release_id = _as_str(
        dig(obj, "release_id", "releaseId", "release.id", "releaseUuid", "release_uuid")
    )

    team = _as_str(dig(obj, "team", "team_name", "teamName", "franchise"))
    if team is None:
        # CardSight often encodes team as attributes like "NBA-NYK".
        attrs = obj.get("attributes")
        if isinstance(attrs, list):
            for attr in attrs:
                text = str(attr).strip()
                if "-" in text and text.upper() == text:
                    team = text
                    break

    parallel = _as_str(
        dig(
            obj,
            "parallel",
            "parallel_name",
            "parallelName",
            "variation",
            "variant",
        )
    )
    if parallel is None:
        parallels = obj.get("parallels")
        if isinstance(parallels, list) and parallels:
            first = parallels[0]
            if isinstance(first, dict):
                parallel = _as_str(first.get("name"))
            else:
                parallel = _as_str(first)

    return CatalogCard(
        provider=provider,
        provider_card_id=external_id,
        sport=_guess_sport(obj),
        player_name=player_name,
        year=year or 0,
        manufacturer=manufacturer or "Unknown",
        set_name=set_name or "Unknown",
        card_number=card_number,
        team=team,
        parallel=parallel,
        rookie_card=_as_bool(dig(obj, "rookie_card", "rookieCard", "is_rookie", "isRookie", "rookie")),
        autograph=_as_bool(dig(obj, "autograph", "auto", "is_autograph", "isAutograph"))
        or (
            isinstance(obj.get("attributes"), list)
            and any(str(a).upper() == "AUTO" for a in obj["attributes"])
        ),
        memorabilia=_as_bool(
            dig(obj, "memorabilia", "mem", "is_memorabilia", "isMemorabilia", "relic")
        ),
        image_url=_as_str(
            dig(
                obj,
                "image_url",
                "imageUrl",
                "image",
                "front_image_url",
                "frontImageUrl",
                "images.front",
            )
        ),
        available_price_estimates=None,
        provider_release_id=provider_release_id,
        release_name=release_name,
        subset=subset,
        year_label=_prefer_year_label(year_label, year),
        card_number_available=card_number_available,
        match_source=None,
    )


def _prefer_year_label(label: Optional[str], year: Optional[int]) -> Optional[str]:
    """Keep season strings like 2025-26; drop redundant bare years."""
    if not label:
        return None
    text = label.strip()
    if not text:
        return None
    if year is not None and text == str(year):
        return None
    return text



def normalize_catalog_results(payload: Any, *, limit: int = 20) -> List[CatalogCard]:
    cards: List[CatalogCard] = []
    for item in extract_list(payload):
        card = normalize_catalog_card(item)
        if card is not None:
            cards.append(card)
        if len(cards) >= limit:
            break
    # Some endpoints may return a single object.
    if not cards and isinstance(payload, dict):
        card = normalize_catalog_card(payload)
        if card is not None:
            cards.append(card)
    return cards


def extract_sale_prices(payload: Any, *, prefer_raw: bool = True) -> List[Decimal]:
    """Extract comparable completed-sale prices from pricing payloads."""
    obj = extract_object(payload)
    candidates: Iterable[Any]
    for key in (
        "sales",
        "completed_sales",
        "completedSales",
        "listings",
        "comps",
        "transactions",
        "data",
    ):
        value = obj.get(key) if isinstance(obj, dict) else None
        if isinstance(value, list):
            candidates = value
            break
    else:
        candidates = extract_list(payload)

    prices: List[Decimal] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        kind = str(
            dig(item, "type", "listing_type", "listingType", "grade_type", "gradeType")
            or ""
        ).lower()
        is_raw = any(token in kind for token in ("raw", "ungraded", "raw_card"))
        is_graded = (not is_raw) and any(
            token in kind for token in ("psa", "bgs", "sgc", "graded", "grade")
        )
        if prefer_raw and is_graded:
            continue
        if not prefer_raw and not is_graded and kind:
            # When preferring graded, skip clearly raw rows.
            if is_raw:
                continue
        price = _as_decimal(
            dig(
                item,
                "price",
                "sale_price",
                "salePrice",
                "amount",
                "sold_price",
                "soldPrice",
                "value",
            )
        )
        if price is not None:
            prices.append(price)
    return prices


def median(values: List[Decimal]) -> Optional[Decimal]:
    if len(values) < 2:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid].quantize(Decimal("0.01"))
    return ((ordered[mid - 1] + ordered[mid]) / Decimal("2")).quantize(Decimal("0.01"))


def confidence_for_sample(sample_size: int) -> str:
    if sample_size >= 8:
        return "high"
    if sample_size >= 3:
        return "medium"
    if sample_size >= 2:
        return "low"
    return "none"
