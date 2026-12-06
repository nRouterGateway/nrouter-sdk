# nrouter-sdk sub-skill: model-constants

Regenerating and checking the generated `MODEL_*` constants shipped in all ten SDKs.

Parent skill: nrouter-sdk

## Source of truth

- Input: `spec/model-catalog-snapshot.json` — a pinned `schema_version` + `catalog_revision` snapshot of the served model catalog.
- Generator: `scripts/generate-model-constants.mjs` (its test: `scripts/generate-model-constants.test.mjs`).

## Rules

- The snapshot is the **sole** input to `scripts/generate-model-constants.mjs`, which emits deterministic `MODEL_*` constants across all 10 SDKs.
- It preserves `canonical` and `moving` identifiers and marks retired models `@deprecated` / `Deprecated` — never deleted.
- Never hand-edit a generated constant; regenerate from the snapshot.

## Verify

```bash
node scripts/generate-model-constants.mjs --check
node --test scripts/generate-model-constants.test.mjs
```
