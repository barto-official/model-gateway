# ADR 0002: Composable prompt builder

| Metadata          | Value                                   |
| ----------------- | --------------------------------------- |
| **Date**          | 2026-12-03                              |
| **Author**        | @barto-official                         |
| **Status**        | `Implemented`                           |
| **Tags**          | prompts, architecture                   |
| **Related**       | [Prompt guide](../../guides/prompts.md) |
| **Supersedes**    | n/a                                     |
| **Superseded by** | n/a                                     |

## 1) Context & Problem Statement

Callers write the `instructions` string for each generation by hand. Role text, safety policies
and output formats get copied between prompts and then drift apart. We want to keep small,
reusable pieces and assemble them, so a policy change is made once.

## 2) Decision & Design

### Decision Statement

Prompts are stored as Markdown files in `prompts/{roles,policies,tasks,formats}/`, loaded once at
startup into an in-memory `PromptCatalog`, and assembled by `PromptBuilder` from a `PromptRecipe`.
The result is a plain string used as the existing `instructions` field.

### Decision Details

- Fixed order: role, policies, task, format, joined by a blank line. Only `task` is required.
  `format` defaults to `markdown` and can be turned off with `None`.
- Components are looked up by `(kind, name)`, never by file path.
- Templates use `str.format`, restricted to plain `{name}` fields. Literal braces are `{{` and `}}`.
- Values are inserted in a single pass and never re-read as templates.
- Missing variables, unused variables, unknown components and duplicate policies are errors.
- `build()` returns `BuiltPrompt` with the text, the components used and a SHA-256 digest.

### Decision Scope

- **In scope:** loading, validating and assembling prompt components.
- **Out of scope:** Jinja, conditionals, hot reload, versioning, HTTP endpoints, named recipes.

### Why this option

It follows the model-registry pattern already in the repo (file, loader adapter, catalog, use
case, bootstrap), keeps `domain` and `application` free of file access, and needs no changes to
`GenerationRequest` or the provider port.

### Trade-offs Accepted

- JSON braces in templates must be doubled. We accept this until templates need logic.

## 4) Options Considered

### Option A: `load_prompt("roles/x.md")` helper

- **Pros:** very small.
- **Cons:** path strings, file reads at request time, typos found late, path traversal risk.

### Option B: Catalog with restricted `str.format` (chosen)

- **Pros:** fails at startup, lookups by name, no template-injection through values.
- **Cons:** more code than Option A; brace escaping.

### Option C: Jinja templates

- **Pros:** conditionals and loops.
- **Cons:** a new dependency and a larger attack surface; not needed yet.

## 5) Consequences

### Positive Consequences

- One place to change a policy or format.
- Broken prompt files stop startup instead of failing a request.

### Negative Consequences / New Risks

- Prompt files are deployed next to the app; the path is set by `MODEL_GATEWAY_PROMPTS__PATH`.

## 8) Revisit Triggers

- Templates need conditionals or loops.
- Prompts must change without a restart.
- The same recipe is repeated in many callers, which suggests named recipes in YAML.
