"""List the OpenAI models the configured API key can use."""

from __future__ import annotations

from openai import APIError, AsyncOpenAI

from model_gateway.adapters.outbound.openai.mapping import exception_to_gateway_error


class OpenAIModelLister:
    """:class:`~model_gateway.application.catalog.ports.ModelIdLister` for OpenAI.

    Calls the Models API (``GET /v1/models``), which returns only the models the API key's
    organization and project may call. The client is borrowed; its owner closes it.
    """

    def __init__(self, client: AsyncOpenAI) -> None:
        """Initialize the lister.

        Args:
            client: Configured OpenAI client (see ``create_openai_client``).
        """
        self._client = client

    async def list_model_ids(self) -> set[str]:
        """Return every model id the API key can access.

        SDK failures are translated to gateway errors the same way as for generation, for
        example ``upstream_auth`` when the key is rejected.

        Returns:
            OpenAI model ids.
        """
        try:
            return {model.id async for model in self._client.models.list()}
        except APIError as exc:
            gateway_error = exception_to_gateway_error(exc)
            raise gateway_error from exc
