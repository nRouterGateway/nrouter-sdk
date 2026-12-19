/**
 * TypeSafe Jev System One Decision Model Example
 *
 * Demonstrates:
 * 1. Setting and validating NROUTER_API_KEY
 * 2. Initializing the nRouter TypeScript client
 * 3. Calling System One rapid classification/decision via POST /v1/decisions
 *    (`client.nr.decisions.create()`) on TypeSafe Jev (`typesafe/jev`)
 * 4. Structured `noul`, `choice`, and `rubric` answers with probabilities
 * 5. Low-latency performance and exact cost settlement
 *
 * Usage:
 *   export NROUTER_API_KEY="sk-nrouter-your-key-here"
 *   npx tsx sdks/js/examples/typesafe-jev-decision.ts
 */

import { nRouter, MODEL_TYPESAFE_JEV } from '../dist/index.mjs';

// 1. Setting and reading NROUTER_API_KEY
const apiKey = process.env.NROUTER_API_KEY;
if (!apiKey) {
  console.error('Set NROUTER_API_KEY before running this live example.');
  process.exit(1);
}

// 2. Initialize nRouter client
const client = new nRouter({
  apiKey,
  baseURL: process.env.NROUTER_BASE_URL ?? 'https://api.nrouter.ai/v1',
});

async function runTypeSafeJevDecision() {
  console.log('======================================================');
  console.log(`Model: ${MODEL_TYPESAFE_JEV} (TypeSafe AI Jev System One)`);
  console.log('======================================================\n');

  const incomingEvent = {
    eventType: 'WIRE_TRANSFER_REQUEST',
    accountId: 'act_94ad8dcd',
    amountUSD: 45000,
    destinationCountry: 'CH',
    isNewBeneficiary: true,
    userTenureDays: 3,
  };

  console.log('Evaluating transaction event for real-time risk decision:');
  console.log(JSON.stringify(incomingEvent, null, 2));

  try {
    // 3. Call System One decision on TypeSafe Jev via POST /v1/decisions
    const { body: decision, meta } = await client.nr.decisions.create({
      model: MODEL_TYPESAFE_JEV,
      state: incomingEvent,
      questions: {
        requires_manual_review: {
          type: 'noul',
          instructions: 'Does this wire transfer require manual fraud review before settlement?',
        },
        action: {
          type: 'choice',
          instructions: 'Select the risk enforcement action for this wire transfer.',
          criteria: {
            ALLOW: 'Normal low-risk activity; settle automatically.',
            FLAG: 'Moderate risk signals; allow with enhanced monitoring.',
            BLOCK: 'High risk of fraud or account takeover; hold for review.',
          },
        },
        risk_severity: {
          type: 'rubric',
          instructions: 'Rate transaction risk severity from 0 (benign) to 2 (critical).',
          criteria: [
            '0: Established account, normal corridor and amount.',
            '1: Elevated amount or new beneficiary with partial trust signals.',
            '2: New account sending large cross-border wire to new beneficiary.',
          ],
        },
      },
    });

    // 4. Output decision verdict
    console.log('\n--- System One Decision Verdict ---');
    console.log(`Decision ID: ${decision.id}`);
    console.log('Answers:    ', JSON.stringify(decision.answers, null, 2));

    // 5. Inspect request metadata
    console.log('\n--- Request Observability & FinOps ---');
    console.log(`Request ID:      ${meta.requestId ?? 'unknown'}`);
    console.log(`Served Model:    ${meta.model ?? MODEL_TYPESAFE_JEV}`);
    console.log(`Gateway Latency: ${meta.latencyMs ?? 'n/a'} ms`);
    console.log(
      `Token Usage:     ${decision.usage.input_tokens} prompt + ` +
        `${decision.usage.output_tokens} completion = ` +
        `${decision.usage.total_tokens} total`,
    );
    if (meta.costStatus === 'exact' && meta.cost !== null) {
      console.log(`Settled Spend:   $${meta.cost.toFixed(6)} USD`);
    } else {
      console.log(`Cost Status:     ${meta.costStatus ?? 'unpriced'}`);
    }
  } catch (error) {
    console.error('Decision error:', error);
  }
}

runTypeSafeJevDecision().catch((err) => {
  console.error('Fatal error:', err);
  process.exit(1);
});
