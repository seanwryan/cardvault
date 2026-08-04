"""Health check endpoint."""

from typing import Dict

from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    summary="Health check",
    description="Returns service health status for monitoring and readiness probes.",
    response_description="Service is healthy",
)
def health_check() -> Dict[str, str]:
    """Return a simple healthy status payload."""
    return {"status": "healthy"}
