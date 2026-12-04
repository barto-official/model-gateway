# ADR 0002: Build the Model Catalog from LiteLLM and models.dev

| Metadata          | Value                                              |
| ----------------- | -------------------------------------------------- |
| **Date**          | 2026-12-04                                         |
| **Author**        | @barto-official                                    |
| **Status**        | `Implemented`                                      |
| **Tags**          | registry, catalog, providers                       |
| **Related**       | PR #14 (model endpoints), PR #15 (catalog sources) |
| **Supersedes**    | N/A                                                |
| **Superseded by** | N/A                                                |

## 1) Context & Problem Statement

**Context:**
The gateway validates every generation request against a model catalog (`config/models.json`):
which models exist, what they support (streaming, tools, vision), their token limits and prices.
The catalog was written by hand. Providers add, change and retire models often, and a hand-kept
file drifts: when this decision was made, the hand-written catalog still listed `o3-mini`, which
OpenAI had already shut down.

**Problem Statement:**
We need to fill the catalog from data that is maintained elsewhere, with a clear rule for where
each field comes from, without building a large ingestion system at the MVP stage.

**Forces / Drivers:**

- Correctness: capability checks should reject unsupported features before calling the provider.
- Freshness: catalog updates should not require code changes.
- Simplicity: one file, one refresh action, no extra infrastructure.
- Provider neutrality: the approach must extend to Anthropic and Google later.

## 2) Decision & Design

### Decision Statement

We will build the catalog from two public, MIT-licensed catalogs, LiteLLM's
`model_prices_and_context_window.json` and models.dev's `api.json`, limited to the models the
provider's Models API reports as available to our API key. An HTTP endpoint,
`POST /v1/registry/refresh`, rebuilds, saves and activates the catalog. Each field has one fixed
source order, written as a table in `application/catalog/field_policy.py`.

### Decision Details

- **Which models enter the catalog:** listed by OpenAI's Models API **and** described by both
  sources **and** a text model **and** not deprecated by either source (models.dev status
  `deprecated` or a LiteLLM shutdown date). Deprecated models are left out, so calling one returns
  `model_not_found`.
- **Field sources** (first source that reports a value wins; otherwise the default):

| Field group                                               | Order                                | Default             | Why                                                       |
| --------------------------------------------------------- | ------------------------------------ | ------------------- | --------------------------------------------------------- |
| Name, description, family, knowledge cutoff, release date | models.dev                           | id / empty          | Only models.dev has them                                  |
| Context window                                            | models.dev, then LiteLLM input limit | empty               | models.dev reports context, input and output separately   |
| Input and output limits                                   | models.dev, then LiteLLM             | empty               | Same                                                      |
| Streaming, system instructions, batch                     | LiteLLM                              | true / true / false | Only LiteLLM reports them                                 |
| Tools, structured output, vision, reasoning, audio        | LiteLLM, then models.dev             | false               | LiteLLM has finer flags and separates "no" from "unknown" |
| Prices (input, output, cached input)                      | models.dev as a set, else LiteLLM    | none                | Never mix sources within one price set                    |

- Sources are trusted: disagreements are not reported or stored.
- `id` and `upstream_model` are both the provider's model id.
- The refresh replaces the whole catalog. It saves the file first (atomically), then swaps the
  in-memory catalog. On any failure, or when no model qualifies, nothing changes.

### Decision Scope

- **In scope:** OpenAI text models; the field policy; the refresh endpoint.
- **Out of scope:** Anthropic and Google (each needs one mapping row per source and a model
  lister); per-model overrides; storing which source supplied each value.
- **Assumptions:** the two sources stay publicly available and keep their current shape.
- **Non-goals:** scheduled sync, review of catalog changes before they go live, multi-worker
  synchronization.

### Why this option

The two sources complement each other: models.dev has descriptions and well-defined limits;
LiteLLM has detailed capability flags and shutdown dates. Together they cover every catalog field
with almost no disagreement on OpenAI models. Asking OpenAI which models the key can use removes
models the account cannot call.

### Trade-offs Accepted

- We accept that catalog changes go live without review, to keep the MVP simple.
- We accept that a refresh updates only the server worker that handled it, until others restart.
- We accept community-maintained data, which can lag behind provider announcements.
- We accept that the refresh endpoint has no authentication until gateway authentication exists.

## 4) Options Considered

### Option A: LiteLLM + models.dev + provider Models API (chosen)

- **Summary:** as described above.
- **Pros:** covers all fields; no hand-written data; extends to other providers.
- **Cons / Risks:** depends on two external files; community data may be wrong or late.

### Option B: Hand-written catalog

- **Summary:** keep editing `config/models.json` by hand.
- **Pros:** full control; no external dependency.
- **Cons / Risks:** drifts from reality (already listed a retired model); does not scale to many
  models and providers.

### Option C: Provider Models API only

- **Summary:** use only OpenAI's `GET /v1/models`.
- **Pros:** official and always current.
- **Cons / Risks:** returns only ids and owners; no limits, capabilities or prices, so capability
  checks would be impossible.

## 5) Consequences

### Positive Consequences

- The catalog can be updated with one call and reflects what the API key can actually use.
- Each field's origin is documented in one table, and that table is tested.

### Negative Consequences / New Risks

- A bad upstream change can disable or misdescribe models until the next refresh.
- The checked-in `config/models.json` changes in git when refreshed in development.

### Impact on Quality Attributes

- **Performance:** a refresh downloads about 12 MB; serving requests is unaffected.
- **Reliability/Availability:** the gateway never needs the network to start; failed refreshes
  leave the current catalog in place.
- **Security:** source URLs come from settings only; the endpoint is unauthenticated for now.
- **Maintainability/Evolvability:** adding a provider is a mapping row per source plus a lister.

## 8) Revisit Triggers

- Gateway authentication is added (protect the refresh endpoint).
- Anthropic or Google is enabled (check how often sources disagree; consider overrides).
- The gateway runs with several workers or replicas (synchronize refreshes).
- Either source changes its format or license.
