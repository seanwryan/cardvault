"""CardVault FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import card_sets, cards, catalog, collections, health, integrations, media
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import engine
from app.services.card_images import media_root

# Ensure models are registered with the metadata before create_all
from app.models import card as _card_model  # noqa: F401
from app.models import card_set as _card_set_model  # noqa: F401
from app.models import catalog as _catalog_model  # noqa: F401
from app.models import checklist_link as _checklist_link_model  # noqa: F401
from app.models import collection as _collection_model  # noqa: F401
from app.models import integration as _integration_model  # noqa: F401
from app.models import checklist_group as _checklist_group_model  # noqa: F401
from app.models import checklist_variant as _checklist_variant_model  # noqa: F401
from app.models import parallel_definition as _parallel_definition_model  # noqa: F401
from app.models import provider_infra as _provider_infra_model  # noqa: F401

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Create missing tables on startup during development.

    New columns on existing tables are applied via Alembic migrations —
    run ``alembic upgrade head`` after pulling schema changes.
    """
    Base.metadata.create_all(bind=engine)
    media_root()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=settings.app_description,
    lifespan=lifespan,
    contact={
        "name": "CardVault",
    },
    license_info={
        "name": "MIT",
    },
    openapi_tags=[
        {
            "name": "Health",
            "description": "Service health and readiness checks.",
        },
        {
            "name": "Cards",
            "description": "Manage sports card inventory — create, read, update, delete, and filter.",
        },
        {
            "name": "Collections",
            "description": (
                "User-created folder hierarchy for organizing cards. "
                "Independent of sport — a folder may hold any sports."
            ),
        },
        {
            "name": "Catalog",
            "description": (
                "Provider-normalized card catalog search and valuation estimates. "
                "Estimates are illustrative and never overwrite inventory automatically."
            ),
        },
        {
            "name": "Media",
            "description": "Local card image uploads and thumbnails.",
        },
        {
            "name": "Integrations",
            "description": "External provider configuration and local usage status.",
        },
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(cards.router)
app.include_router(collections.router)
app.include_router(catalog.router)
app.include_router(card_sets.router)
app.include_router(integrations.router)
app.include_router(media.router)
app.mount(
    settings.media_url_prefix,
    StaticFiles(directory=str(media_root())),
    name="media",
)
