"""CLI: enrich an existing CardSet from CardSight release detail.

Usage (from backend/):
  .venv/bin/python -m app.scripts.enrich_card_set <card_set_id>
  .venv/bin/python -m app.scripts.enrich_card_set --name "NBA Hoops"
"""

from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.card_set import CardSet
from app.services import card_set_enrichment as enrichment_service


def _find_card_set(db, *, card_set_id: str | None, name: str | None) -> CardSet:
    if card_set_id:
        card_set = db.get(CardSet, card_set_id)
        if card_set is None:
            raise SystemExit(f"CardSet not found: {card_set_id}")
        return card_set
    assert name is not None
    pattern = f"%{name.strip()}%"
    rows = list(
        db.scalars(
            select(CardSet)
            .where(CardSet.display_name.ilike(pattern))
            .order_by(CardSet.display_name.asc())
            .limit(10)
        ).all()
    )
    if not rows:
        raise SystemExit(f"No CardSet matching name: {name}")
    if len(rows) > 1:
        print("Multiple matches:")
        for row in rows:
            print(f"  {row.id}  {row.display_name}  year={row.year}  mfr={row.manufacturer}")
        raise SystemExit("Pass --id with the desired CardSet id.")
    return rows[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enrich a CardSet from CardSight release detail")
    parser.add_argument("card_set_id", nargs="?", help="CardSet UUID")
    parser.add_argument("--id", dest="id_opt", help="CardSet UUID (alternative)")
    parser.add_argument("--name", help="Match CardSet display_name (substring)")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-merge even when fields already look populated",
    )
    args = parser.parse_args(argv)

    card_set_id = args.id_opt or args.card_set_id
    if not card_set_id and not args.name:
        parser.error("Provide a card_set_id or --name")

    db = SessionLocal()
    try:
        card_set = _find_card_set(db, card_set_id=card_set_id, name=args.name)
        print("=== CardSet before enrichment ===")
        print(json.dumps(enrichment_service.snapshot_card_set(card_set), indent=2, default=str))

        result = enrichment_service.enrich_card_set(
            db,
            card_set,
            force=args.force or enrichment_service.card_set_needs_enrichment(card_set),
            commit=True,
        )

        print("\n=== Provider response fields ===")
        print(json.dumps(result.get("provider_response_fields") or {}, indent=2, default=str))
        print("\n=== Normalized values ===")
        print(json.dumps(result.get("normalized") or {}, indent=2, default=str))
        print("\n=== CardSet after enrichment ===")
        print(json.dumps(result.get("after") or {}, indent=2, default=str))
        print("\n=== Summary ===")
        print(
            json.dumps(
                {
                    "external_call_made": result.get("external_call_made"),
                    "changed_fields": result.get("changed_fields"),
                    "skipped": result.get("skipped"),
                    "skip_reason": result.get("skip_reason"),
                },
                indent=2,
            )
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
