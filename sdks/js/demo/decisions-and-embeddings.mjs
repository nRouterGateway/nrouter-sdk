#!/usr/bin/env node
/**
 * Minimal nRouter Decisions + Embeddings demo (`POST /v1/decisions`, `POST /v1/embeddings`).
 *
 * Uses live catalog defaults (`typesafe/jev` and `openai/text-embedding-3-small`),
 * pins `maxRetries: 0`, and prints settled `x-nr-*` metadata without fabricating $0
 * on unpriced responses.
 *
 * Usage:
 *   (cd sdks/js && npm run build)
 *   export NROUTER_API_KEY="sk-nrouter-..."
 *   node sdks/js/demo/decisions-and-embeddings.mjs
 */

import { isPriced, nRouter } from '../dist/index.mjs';

const apiKey = process.env.NROUTER_API_KEY;
if (!apiKey) {
  console.error('Set NROUTER_API_KEY before running this demo.');
  process.exit(1);
}

const baseURL = process.env.NROUTER_BASE_URL || 'https://api.nrouter.ai/v1';
const decisionModel = process.env.NROUTER_DECISION_MODEL || 'typesafe/jev';
const embeddingModel = process.env.NROUTER_EMBEDDING_MODEL || 'openai/text-embedding-3-small';

const client = new nRouter({ apiKey, baseURL, maxRetries: 0 });

const decision = await client.nr.decisions.create({
  model: decisionModel,
  input: 'Customer requested a standard shipping status update on an existing order.',
  questions: {
    auto_approve: {
      type: 'noul',
      instructions: 'Can this support inquiry be answered automatically without escalation?',
    },
  },
});

console.log('[decisions]', {
  requestId: decision.meta.requestId,
  model: decision.meta.model,
  host: decision.meta.host,
  costStatus: decision.meta.costStatus,
  cost: isPriced(decision.meta) ? decision.meta.cost : null,
  answers: decision.body.answers,
});

const embedding = await client.nr.media.embeddings({
  model: embeddingModel,
  input: 'Customer requested a standard shipping status update on an existing order.',
});

console.log('[embeddings]', {
  requestId: embedding.meta.requestId,
  model: embedding.meta.model,
  host: embedding.meta.host,
  costStatus: embedding.meta.costStatus,
  cost: isPriced(embedding.meta) ? embedding.meta.cost : null,
  dimensions: embedding.body?.data?.[0]?.embedding?.length ?? null,
});
