# Composable prompts

Prompts are built from small Markdown files instead of one long string per use case.

```text
prompts/
├── roles/assistant.md
├── policies/concise.md
├── tasks/summarize.md
└── formats/markdown.md
```

The file name (without `.md`) is the component name. Names use `a-z`, `0-9`, `_` and `-`.
The folder is read from `MODEL_GATEWAY_PROMPTS__PATH` (default `prompts`).

## Building a prompt

```python
from model_gateway.bootstrap import build_prompt_builder
from model_gateway.domain.prompts import PromptRecipe

builder = build_prompt_builder(settings)
built = builder.build(
    PromptRecipe(
        role="assistant",
        policies=["concise", "no_guessing"],
        task="summarize",
        variables={"audience": "engineers"},
    )
)
# built.text -> TextGenerationCall(instructions=...)
```

Parts are always joined in this order: role, policies, task, format.

| Field       | Required | Default    | Notes                                   |
| ----------- | -------- | ---------- | --------------------------------------- |
| `task`      | yes      |            |                                         |
| `role`      | no       | none       | Skipped when not set.                   |
| `policies`  | no       | empty      | Order is kept; duplicates are rejected. |
| `format`    | no       | `markdown` | `None` leaves the format section out.   |
| `variables` | no       | empty      | Must match the `{fields}` used exactly. |

## Writing templates

- Use `{name}` for variables. Nothing else is allowed inside braces (no `{a.b}`, `{a[0]}`,
  `{a!r}` or `{a:>5}`).
- Write literal braces twice: `{{"answer": "..."}}`.
- A missing variable, or a variable no selected component uses, is an error.

## Safety notes

Variable values are limited to 2,000 characters and are never parsed as templates. They are still
text the model reads, so put untrusted user text in the `input` messages, not in variables.

## Errors

| Code                         | Meaning                                  |
| ---------------------------- | ---------------------------------------- |
| `prompt_component_not_found` | A named component does not exist.        |
| `prompt_variable_missing`    | A template field has no value.           |
| `prompt_variable_unused`     | A variable is not used by any component. |
