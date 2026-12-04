# Catalog source fixtures

Trimmed excerpts of the two public model catalogs the gateway reads, taken on 2026-12-04.
Tests parse these instead of downloading the real files.

| File | Source | License |
| --- | --- | --- |
| `litellm.json` | [`model_prices_and_context_window.json`](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json) from BerriAI/litellm | MIT |
| `models_dev.json` | [`https://models.dev/api.json`](https://models.dev/api.json) from anomalyco/models.dev | MIT |

Rows were chosen to cover the cases the adapters must handle: a current chat model, a
`responses`-only model without streaming, deprecated models, an embedding model, an image model,
provider-prefixed and Azure keys, and another provider's model. Some price variants, benchmarks
and experimental fields were removed to keep the files short.
