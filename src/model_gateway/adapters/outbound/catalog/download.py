"""Download a catalog file and report failures as one gateway error."""

from __future__ import annotations

from typing import Any

import httpx

from model_gateway.domain.errors import UpstreamError

SOURCE_UNAVAILABLE = "catalog_source_unavailable"


async def fetch_json_object(client: httpx.AsyncClient, url: str, *, source: str) -> dict[str, Any]:
    """GET ``url`` and return its body as a JSON object.

    Args:
        client: HTTP client to use.
        url: Address of the catalog file.
        source: Source name used in error messages.

    Returns:
        The decoded top-level JSON object.

    Raises:
        UpstreamError: With code ``catalog_source_unavailable`` when the request fails, the
            status is not successful, or the body is not a JSON object.
    """
    try:
        response = await client.get(url)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        msg = f"Could not download the {source} catalog: {exc}"
        raise UpstreamError(msg, code=SOURCE_UNAVAILABLE) from exc
    if not isinstance(data, dict):
        msg = f"The {source} catalog is not a JSON object."
        raise UpstreamError(msg, code=SOURCE_UNAVAILABLE)
    return data
